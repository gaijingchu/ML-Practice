"""Compare the Meal Prep Advisor with the two baselines on the same 20 scenarios.

Three views of the same data:
  * Scorecard: the mean of every metric, and per metric how many scenarios each method wins.
  * Pareto: for each scenario and each pair of methods, does one dominate the other on all seven metrics?
  * Preference score: each user's own weights over the seven metrics (Preferences sheet).
    Within a user, every metric is min-max scaled over that user's 15 runs (5 scenarios x 3 methods),
    so 1 is the best value the user saw and 0 the worst; the score is the weighted mean of the scaled values.

Writes
    ../../results_ml/*.csv, RESULTS.md        tables, readable
    ../../report_ml/generated/*.tex           table rows and numbers used by the writeup
    ../../report_ml/figures/preference_score.pdf/.png

Usage:
    python analyze.py
"""
import csv
import random
import statistics as st
from math import comb
from pathlib import Path

from load_runs import METHODS, METRICS, NAME, USERS, load
from plot_scores import plot_scores

ROOT = Path(__file__).resolve().parents[2]
RESULTS, GEN = ROOT / "results_ml", ROOT / "report_ml" / "generated"
TITLES = ROOT / "code" / "nutrition" / "data" / "recipe_titles.csv"
FIGURES = [ROOT / "results_ml", ROOT / "report_ml" / "figures"]
SHORT_HEAD = {"shop_min": "Shop", "prep_min": "Prep", "price_usd": "Price", "tastiness": "Taste",
              "nutrition": "Nutr.", "diet_violation": "Diet", "decide_min": "Decide"}
PAIRS = [("advisor", "google"), ("advisor", "deepseek"), ("deepseek", "google")]


# ---------------------------------------------------------------- comparisons
def advantage(s, a, b, key, sign):
    """> 0 if method a is better than method b on this metric in scenario s, < 0 if worse, 0 for a tie."""
    return (s[a][key] - s[b][key]) * sign


def dominance(s, a, b):
    adv = [advantage(s, a, b, key, sign) for key, _, _, _, sign in METRICS]
    if all(x >= 0 for x in adv) and any(x > 0 for x in adv):
        return a
    if all(x <= 0 for x in adv) and any(x < 0 for x in adv):
        return b
    return "tradeoff"


def preference_scores(scenarios, weights, equal=False):
    """Weighted mean of min-max scaled metrics, scaled within each user. Returns {(user, index, method): score}."""
    out = {}
    for user in USERS:
        mine = [s for s in scenarios if s["user"] == user]
        w = {k: 1 if equal else weights[user][k] for k, *_ in METRICS}
        for s in mine:
            for m in METHODS:
                total = 0.0
                for key, _, _, _, sign in METRICS:
                    vals = [t[mm][key] for t in mine for mm in METHODS]
                    lo, hi = min(vals), max(vals)
                    x = s[m][key]
                    scaled = 1.0 if hi == lo else ((hi - x) if sign < 0 else (x - lo)) / (hi - lo)
                    total += w[key] * scaled
                out[(user, s["index"], m)] = total / sum(w.values())
    return out


def sign_test(wins, losses):
    """Two-sided exact sign test, ties dropped."""
    n = wins + losses
    if n == 0:
        return 1.0
    k = min(wins, losses)
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n)


def bootstrap_ci(diffs, reps=20000, seed=0):
    rng = random.Random(seed)
    means = sorted(st.mean(rng.choices(diffs, k=len(diffs))) for _ in range(reps))
    return means[int(0.025 * reps)], means[int(0.975 * reps) - 1]


def summarise(scenarios, weights):
    score = preference_scores(scenarios, weights)
    equal = preference_scores(scenarios, weights, equal=True)
    metric_rows = []
    for key, _, label, unit, sign in METRICS:
        row = dict(key=key, label=label, unit=unit, sign=sign,
                   **{m: st.mean(s[m][key] for s in scenarios) for m in METHODS})
        for a, b in PAIRS:
            adv = [advantage(s, a, b, key, sign) for s in scenarios]
            row[f"{a}_vs_{b}"] = (sum(x > 0 for x in adv), sum(x == 0 for x in adv), sum(x < 0 for x in adv))
        metric_rows.append(row)

    pareto = {}
    for a, b in PAIRS:
        outcomes = [dominance(s, a, b) for s in scenarios]
        pareto[(a, b)] = dict(a=outcomes.count(a), b=outcomes.count(b), tradeoff=outcomes.count("tradeoff"))

    def pref_block(sc):
        block = {"by_user": {}, "overall": {m: st.mean(sc[(s["user"], s["index"], m)] for s in scenarios) for m in METHODS}}
        for user in USERS:
            block["by_user"][user] = {m: st.mean(sc[(user, i, m)] for i in range(1, 6)) for m in METHODS}
        for b in ("google", "deepseek"):
            diffs = [sc[(s["user"], s["index"], "advisor")] - sc[(s["user"], s["index"], b)] for s in scenarios]
            wins, losses = sum(d > 1e-12 for d in diffs), sum(d < -1e-12 for d in diffs)
            block[b] = dict(wins=wins, losses=losses, ties=20 - wins - losses, mean_diff=st.mean(diffs),
                            ci=bootstrap_ci(diffs), p=sign_test(wins, losses),
                            by_user={u: sum(d > 1e-12 for d, s in zip(diffs, scenarios) if s["user"] == u) for u in USERS})
        best = [max(METHODS, key=lambda m: sc[(s["user"], s["index"], m)]) for s in scenarios]
        block["best_count"] = {m: best.count(m) for m in METHODS}
        return block

    return metric_rows, pareto, score, pref_block(score), pref_block(equal)


# ---------------------------------------------------------------- formatting
def mmss(minutes):
    total = round(abs(minutes) * 60)
    return f"{total // 60}:{total % 60:02d}"


def plain(key, x):
    if key == "decide_min":
        return mmss(x)
    if key == "diet_violation":
        return f"{100 * x:.0f}%"
    if key == "price_usd":
        return f"{x:.2f}"
    if key in ("shop_min", "prep_min"):
        return f"{x:.1f}"
    return f"{x:.2f}"


def tex_num(key, x):
    return plain(key, x).replace("%", r"\%").replace("-", "$-$")


UNIT_TEX = {"min": "min", "US$": r"US\$", "0-5": "0--5", "Ofcom score": "Ofcom", "0/1": "share"}


def write_tex(scenarios, metric_rows, pareto, score, pref, equal):
    GEN.mkdir(parents=True, exist_ok=True)

    # --- scorecard: means of the three methods and the advisor's record against each baseline
    lines = []
    for r in metric_rows:
        unit = "min:sec" if r["key"] == "decide_min" else UNIT_TEX[r["unit"]]
        vals = {m: r[m] for m in METHODS}
        best = (min if r["sign"] < 0 else max)(vals.values())
        cells = []
        for m in METHODS:
            c = tex_num(r["key"], vals[m])
            cells.append(rf"\textbf{{{c}}}" if vals[m] == best and list(vals.values()).count(best) < 3 else c)
        wg, tg, lg = r["advisor_vs_google"]
        wd, td, ld = r["advisor_vs_deepseek"]
        lines.append(f"{r['label']} & {unit} & {'higher' if r['sign'] > 0 else 'lower'} & " + " & ".join(cells)
                     + rf" & \wtl{{google}}{{{wg}}}{{{tg}}}{{{lg}}} & \wtl{{deepseek}}{{{wd}}}{{{td}}}{{{ld}}} \\")
    (GEN / "scorecard_rows.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # --- preference score by user
    lines = []
    for user, uid in USERS.items():
        u = pref["by_user"][user]
        best = max(u.values())
        cells = [(rf"\textbf{{{u[m]:.2f}}}" if u[m] == best else f"{u[m]:.2f}") for m in METHODS]
        lines.append(f"{uid} & " + " & ".join(cells) + f" & {pref['google']['by_user'][user]} of 5"
                     f" & {pref['deepseek']['by_user'][user]} of 5 \\\\")
    o = pref["overall"]
    best = max(o.values())
    cells = [(rf"\textbf{{{o[m]:.2f}}}" if o[m] == best else f"{o[m]:.2f}") for m in METHODS]
    lines.append(r"\midrule" + "\n" + r"\textbf{All 20 scenarios} & " + " & ".join(cells)
                 + f" & {pref['google']['wins']} of 20 & {pref['deepseek']['wins']} of 20 \\\\")
    (GEN / "preference_rows.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # --- per-scenario matrix (appendix)
    lines, prev = [], None
    mark = {"advisor": r"\textbf{Advisor}", "google": "Google", "deepseek": "DeepSeek", "tradeoff": r"\textcolor{muted}{neither}"}
    for s in scenarios:
        if prev is not None and s["user"] != prev:
            lines.append(r"\midrule")
        prev = s["user"]
        u = {m: score[(s["user"], s["index"], m)] for m in METHODS}
        best = max(u.values())
        cells = [(rf"\textbf{{{u[m]:.2f}}}" if u[m] == best else f"{u[m]:.2f}") for m in METHODS]
        user = s["user_id"] if s["index"] == 1 else ""
        lines.append(f"{user} & {s['label']} & " + " & ".join(cells) + " & "
                     + mark[dominance(s, "advisor", "google")] + " & " + mark[dominance(s, "advisor", "deepseek")] + r" \\")
    (GEN / "scenario_rows.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # --- the advisor's 20 runs (appendix)
    with open(TITLES, newline="", encoding="utf-8") as fh:
        titles = {int(r["row"]): r["title"] for r in csv.DictReader(fh)}
    esc = lambda t: t.replace("&", r"\&").replace("%", r"\%").replace("$", r"\$")
    lines, prev = [], None
    for n, s in enumerate(scenarios, 1):
        if prev is not None and s["user"] != prev:
            lines.append(r"\addlinespace[3pt]")
        prev = s["user"]
        a = s["advisor"]
        lines.append(f"A{n} & {s['user_id'] if s['index'] == 1 else ''} & {esc(s['label'])} & {esc(titles[a['row']])} & "
                     f"{a['shop_min']:g} & {a['prep_min']:g} & {a['price_usd']:.2f} & {a['tastiness']:g} & "
                     f"{tex_num('nutrition', a['nutrition']).replace('.00', '')} & {a['diet_violation']:g} & {mmss(a['decide_min'])} \\\\")
    (GEN / "advisor_runs.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # --- numbers quoted in the text
    nums = {}
    for (a, b), d in pareto.items():
        tag = {"advisor": "Adv", "google": "Goo", "deepseek": "Deep"}
        nums[f"Dom{tag[a]}Over{tag[b]}"] = d["a"]
        nums[f"Dom{tag[b]}Over{tag[a]}"] = d["b"]
        nums[f"Trade{tag[a]}{tag[b]}"] = d["tradeoff"]
    for b, tag in (("google", "Goo"), ("deepseek", "Deep")):
        p = pref[b]
        nums[f"PrefWins{tag}"] = p["wins"]
        nums[f"PrefLoss{tag}"] = p["losses"]
        nums[f"PrefDiff{tag}"] = f"{p['mean_diff']:.2f}".replace("-", "$-$")
        nums[f"PrefLo{tag}"] = f"{p['ci'][0]:.2f}".replace("-", "$-$")
        nums[f"PrefHi{tag}"] = f"{p['ci'][1]:.2f}".replace("-", "$-$")
        nums[f"PrefP{tag}"] = f"{p['p']:.3f}" if p["p"] >= 0.001 else "0.001"
        nums[f"EqWins{tag}"] = equal[b]["wins"]
        nums[f"EqDiff{tag}"] = f"{equal[b]['mean_diff']:.2f}"
    for m, tag in (("google", "Goo"), ("deepseek", "Deep"), ("advisor", "Adv")):
        nums[f"Pref{tag}"] = f"{pref['overall'][m]:.2f}"
        nums[f"Eq{tag}"] = f"{equal['overall'][m]:.2f}"
        nums[f"Best{tag}"] = pref["best_count"][m]
    for r in metric_rows:
        tag = {"shop_min": "Shop", "prep_min": "Prep", "price_usd": "Price", "tastiness": "Taste",
               "nutrition": "Nutr", "diet_violation": "Diet", "decide_min": "Decide"}[r["key"]]
        for m, mt in (("google", "Goo"), ("deepseek", "Deep"), ("advisor", "Adv")):
            nums[f"{tag}{mt}"] = tex_num(r["key"], r[m])
        for b, bt in (("google", "Goo"), ("deepseek", "Deep")):
            w, t, l = r[f"advisor_vs_{b}"]
            nums[f"{tag}WinVs{bt}"], nums[f"{tag}LossVs{bt}"] = w, l
    body = "\n".join(rf"\newcommand{{\{k}}}{{{v}}}" for k, v in nums.items())
    (GEN / "numbers.tex").write_text(body + "\n", encoding="utf-8")


def write_results(scenarios, metric_rows, pareto, score, pref, equal):
    RESULTS.mkdir(parents=True, exist_ok=True)
    with open(RESULTS / "scorecard.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["metric", "unit", "better", "mean_google", "mean_deepseek", "mean_advisor",
                    "advisor_vs_google_win_tie_loss", "advisor_vs_deepseek_win_tie_loss", "deepseek_vs_google_win_tie_loss"])
        for r in metric_rows:
            w.writerow([r["label"], r["unit"], "higher" if r["sign"] > 0 else "lower",
                        *(round(r[m], 3) for m in METHODS),
                        *("/".join(map(str, r[f"{a}_vs_{b}"])) for a, b in PAIRS)])
    with open(RESULTS / "by_scenario.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["user", "anon_id", "scenario", *(f"pref_score_{m}" for m in METHODS),
                    "pareto_advisor_vs_google", "pareto_advisor_vs_deepseek", "pareto_deepseek_vs_google"])
        for s in scenarios:
            w.writerow([s["user_id"], s["user"], s["label"], *(round(score[(s["user"], s["index"], m)], 4) for m in METHODS),
                        *(dominance(s, a, b) for a, b in PAIRS)])

    L = ["# Meal Prep Advisor against the baselines", "",
         "Generated by `code/evaluation/analyze.py` from `Baselines_10_29.xlsx` (20 scenarios x 3 methods).", "",
         "## Scorecard", "", "| Metric | Better | Google | DeepSeek | Advisor | Advisor vs Google (W/T/L) | Advisor vs DeepSeek (W/T/L) |",
         "|---|---|---|---|---|---|---|"]
    for r in metric_rows:
        L.append(f"| {r['label']} | {'higher' if r['sign'] > 0 else 'lower'} | "
                 + " | ".join(plain(r["key"], r[m]) for m in METHODS) + " | "
                 + " | ".join("/".join(map(str, r[f"advisor_vs_{b}"])) for b in ("google", "deepseek")) + " |")
    L += ["", "## Pareto comparison per scenario", "", "| Pair | first dominates | second dominates | trade-off |", "|---|---|---|---|"]
    for (a, b), d in pareto.items():
        L.append(f"| {NAME[a]} vs {NAME[b]} | {d['a']} | {d['b']} | {d['tradeoff']} |")
    for title, block in (("Preference score (each user's own weights)", pref), ("Preference score, equal weights", equal)):
        L += ["", f"## {title}", "", "| User | Google | DeepSeek | Advisor |", "|---|---|---|---|"]
        for user, uid in USERS.items():
            L.append(f"| {uid} | " + " | ".join(f"{block['by_user'][user][m]:.3f}" for m in METHODS) + " |")
        L.append("| All | " + " | ".join(f"{block['overall'][m]:.3f}" for m in METHODS) + " |")
        for b in ("google", "deepseek"):
            p = block[b]
            L.append(f"\nAdvisor vs {NAME[b]}: higher score in {p['wins']} of 20 scenarios, lower in {p['losses']}; "
                     f"mean difference {p['mean_diff']:+.3f} (95% bootstrap CI {p['ci'][0]:+.3f} to {p['ci'][1]:+.3f}); "
                     f"sign test p = {p['p']:.4f}.")
        L.append(f"\nBest of the three per scenario: " + ", ".join(f"{NAME[m]} {block['best_count'][m]}" for m in METHODS))
    (RESULTS / "RESULTS.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def main():
    runs, scenarios, weights = load()
    metric_rows, pareto, score, pref, equal = summarise(scenarios, weights)
    write_tex(scenarios, metric_rows, pareto, score, pref, equal)
    write_results(scenarios, metric_rows, pareto, score, pref, equal)
    plot_scores(scenarios, score, pref, FIGURES)
    print((RESULTS / "RESULTS.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
