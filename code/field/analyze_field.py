"""Model metric, model selection, power calculation and pilot results for the field-evaluation writeup.

Model metric (one number per run): the user's preference-weighted mean of the seven metrics, each rescaled
with fixed anchors, 1 = the best value and 0 = the worst value among all 40 baseline runs. The anchors do not
move when a model is added, and the same formula turns field measurements into the task metric.

Writes ../../results_field/RESULTS.md and ../../report_field/generated/*.tex.

Usage:
    python analyze_field.py
"""
import math
import random
import re
import statistics as st
from pathlib import Path

from load_field import ADVISORS, METHODS, METRICS, NAME, SHORT, USERS, load

ROOT = Path(__file__).resolve().parents[2]
RESULTS, GEN = ROOT / "results_field", ROOT / "report_field" / "generated"
ALL = [k for k, *_ in METRICS]
SUBSET4 = ["tastiness", "nutrition", "diet_violation", "decide_min"]     # recorded for every User 4 run
Z = 1.959964 + 0.841621                                                     # two-sided 5 %, 80 % power


def anchors(runs):
    out = {}
    for key, _, _, sign in METRICS:
        vals = [r[key] for r in runs if r["method"] in ("google", "deepseek")]
        best, worst = (max(vals), min(vals)) if sign > 0 else (min(vals), max(vals))
        out[key] = (best, worst)
    return out


def score(values, w, anc, keys):
    """Weighted mean of anchored values over `keys`; every key must be present."""
    total = 0.0
    for k in keys:
        best, worst = anc[k]
        x = values[k]
        assert x is not None, (k, values)
        total += w[k] * (x - worst) / (best - worst)
    return total / sum(w[k] for k in keys)


def table_by(runs):
    by = {}
    for r in runs:
        by[(r["user"], r["index"], r["method"])] = r
    return by


def main():
    runs, weights, pilot = load()
    anc = anchors(runs)
    by = table_by(runs)
    lines = ["# Field-evaluation numbers", "", "Anchors (best, worst) from the 40 baseline runs:", ""]
    for k, *_ in METRICS:
        lines.append(f"- {k}: best {anc[k][0]:g}, worst {anc[k][1]:g}")
    nums = {}

    # ---------------------------------------------------------------- model selection: Users 1 and 4
    sel = {}
    for user, keys in (("koala", ALL), ("hamster", SUBSET4)):
        for m in METHODS:
            scores = [score(by[(user, i, m)], weights[user], anc, keys) for i in range(1, 6) if (user, i, m) in by
                      and all(by[(user, i, m)][k] is not None for k in keys)]
            sel[(user, m)] = (st.mean(scores), len(scores)) if scores else (None, 0)
    lines += ["", "## Model selection (mean model metric over the user's five scenarios)", "",
              "| Method | User 1 (all 7 metrics) | User 4 (4 metrics recorded for every run) |", "|---|---|---|"]
    for m in METHODS:
        a, b = sel[("koala", m)], sel[("hamster", m)]
        lines.append(f"| {NAME[m]} | {a[0]:.3f} (n={a[1]}) | {b[0]:.3f} (n={b[1]}) |" if a[0] is not None and b[0] is not None
                     else f"| {NAME[m]} | {a} | {b} |")
    best1 = max(ADVISORS, key=lambda m: sel[("koala", m)][0])
    best4 = max(ADVISORS, key=lambda m: sel[("hamster", m)][0])
    rank = lambda user, m: sorted(ADVISORS, key=lambda x: -sel[(user, x)][0]).index(m) + 1
    lines += ["", f"Best on User 1: {NAME[best1]} (its rank on User 4: {rank('hamster', best1)})",
              f"Best on User 4: {NAME[best4]} (its rank on User 1: {rank('koala', best4)})"]
    # selection rule: the highest mean of the two users' scores (each user on the metrics recorded for every candidate)
    pooled_sel = {m: (sel[("koala", m)][0] + sel[("hamster", m)][0]) / 2 for m in METHODS}
    chosen = max(ADVISORS, key=lambda m: pooled_sel[m])
    lines += [f"Selection score (mean of the two users): " + ", ".join(f"{NAME[m]} {pooled_sel[m]:.3f}" for m in METHODS),
              f"Chosen: {NAME[chosen]}"]
    rows = []
    for m in METHODS:
        cells = []
        for v, best in ((sel[("koala", m)][0], max(sel[("koala", x)][0] for x in METHODS)),
                        (sel[("hamster", m)][0], max(sel[("hamster", x)][0] for x in METHODS)),
                        (pooled_sel[m], max(pooled_sel.values()))):
            cells.append(rf"\textbf{{{v:.2f}}}" if abs(v - best) < 1e-12 else f"{v:.2f}")
        rows.append(f"{NAME[m]} & " + " & ".join(cells) + r" \\")
        if m == "deepseek":
            rows.append(r"\midrule")
    nums.update(SelBestOne=NAME[best1], SelBestFour=NAME[best4], SelChosen=NAME[chosen], SelChosenScore=f"{pooled_sel[chosen]:.2f}",
                SelRankBestOneOnFour=rank("hamster", best1), SelRankBestFourOnOne=rank("koala", best4))

    # ---------------------------------------------------------------- the advisor against today's tools (Inkling, all 20)
    diffs = {"google": [], "deepseek": []}
    for user in USERS:
        for i in range(1, 6):
            s_adv = score(by[(user, i, "inkling")], weights[user], anc, ALL)
            for b in diffs:
                diffs[b].append(s_adv - score(by[(user, i, b)], weights[user], anc, ALL))
    pooled = diffs["google"] + diffs["deepseek"]
    mean_d, sd_d = st.mean(pooled), st.stdev(pooled)
    lines += ["", "## Inkling advisor minus baseline, model metric, 20 scenarios", ""]
    for b, d in diffs.items():
        lines.append(f"- vs {NAME[b]}: mean {st.mean(d):+.3f}, sd {st.stdev(d):.3f}, advisor higher in {sum(x > 0 for x in d)}/20")
    lines.append(f"- pooled (40 pairs): mean {mean_d:+.3f}, sd {sd_d:.3f}")
    for b, tag in (("google", "Goo"), ("deepseek", "Deep")):
        nums[f"Diff{tag}"] = f"{st.mean(diffs[b]):.2f}"
        nums[f"Sd{tag}"] = f"{st.stdev(diffs[b]):.2f}"
        nums[f"Wins{tag}"] = sum(x > 0 for x in diffs[b])
    nums.update(DiffPooled=f"{mean_d:.2f}", SdPooled=f"{sd_d:.2f}")

    # ---------------------------------------------------------------- per user, model metric (final report, Table 4)
    rng = random.Random(718)
    comp_rows = []
    lines += ["", "## Model metric per user (Inkling advisor and the two baselines, 7 metrics)", "",
              "| User | Google | DeepSeek | Advisor | Advisor > Google | Advisor > DeepSeek |", "|---|---|---|---|---|---|"]
    allsc = {m: [] for m in ("google", "deepseek", "inkling")}
    for user in USERS:
        sc = {m: [score(by[(user, i, m)], weights[user], anc, ALL) for i in range(1, 6)] for m in allsc}
        for m in allsc:
            allsc[m] += sc[m]
        wg = sum(a > g for a, g in zip(sc["inkling"], sc["google"]))
        wd = sum(a > d for a, d in zip(sc["inkling"], sc["deepseek"]))
        means = [st.mean(sc[m]) for m in allsc]
        cells = [rf"\textbf{{{v:.2f}}}" if v == max(means) else f"{v:.2f}" for v in means]
        comp_rows.append(f"{USERS[user]} & " + " & ".join(cells) + f" & {wg} of 5 & {wd} of 5 \\\\")
        lines.append(f"| {USERS[user]} | " + " | ".join(f"{v:.3f}" for v in means) + f" | {wg}/5 | {wd}/5 |")
    means = [st.mean(allsc[m]) for m in allsc]
    cells = [rf"\textbf{{{v:.2f}}}" if v == max(means) else f"{v:.2f}" for v in means]
    comp_rows.append(r"\midrule")
    comp_rows.append(r"\textbf{All 20 scenarios} & " + " & ".join(cells)
                     + f" & {nums['WinsGoo']} of 20 & {nums['WinsDeep']} of 20 \\\\")
    for b, tag in (("google", "Goo"), ("deepseek", "Deep")):
        d = diffs[b]
        boot = sorted(st.mean(rng.choice(d) for _ in d) for _ in range(5000))
        k, n = sum(x > 0 for x in d), sum(x != 0 for x in d)
        p_sign = min(1.0, 2 * sum(math.comb(n, j) for j in range(min(k, n - k) + 1)) / 2 ** n)
        nums[f"Ci{tag}Lo"], nums[f"Ci{tag}Hi"] = f"{boot[124]:.2f}", f"{boot[4874]:.2f}"
        nums[f"Sign{tag}P"] = f"{p_sign:.3f}"
        lines.append(f"- advisor - {NAME[b]}: mean {st.mean(d):+.3f}, 95% bootstrap CI [{boot[124]:+.3f}, {boot[4874]:+.3f}], sign test p {p_sign:.3f}")
    nums.update(MeanGoo=f"{means[0]:.2f}", MeanDeep=f"{means[1]:.2f}", MeanAdv=f"{means[2]:.2f}")

    # ---------------------------------------------------------------- per scenario, model metric (final report, Appendix A)
    scen_rows = []
    for user in USERS:
        for i in range(1, 6):
            vals = []
            for m in METHODS:
                r = by.get((user, i, m))
                ok = r is not None and all(r[k] is not None for k in ALL) and not (user == "hamster" and m in ("dsh_luna", "codex_luna"))
                vals.append(score(r, weights[user], anc, ALL) if ok else None)
            best = max(v for v in vals if v is not None)
            cells = ["--" if v is None else (rf"\textbf{{{v:.2f}}}" if abs(v - best) < 1e-12 else f"{v:.2f}") for v in vals]
            scen_rows.append(f"{USERS[user] if i == 1 else ''} & {SHORT[user][i - 1]} & " + " & ".join(cells) + r" \\")
        scen_rows.append(r"\addlinespace[2pt]")

    # ---------------------------------------------------------------- power (two-period crossover, paired difference)
    # Expected effect: the chosen configuration against both baselines on Users 1 and 4 (User 4 on its four metrics).
    # Spread: the widest data we have, the Inkling advisor against both baselines over all four users and seven metrics.
    eff = []
    for user, keys in (("koala", ALL), ("hamster", SUBSET4)):
        for i in range(1, 6):
            s_adv = score(by[(user, i, chosen)], weights[user], anc, keys)
            for b in ("google", "deepseek"):
                eff.append(s_adv - score(by[(user, i, b)], weights[user], anc, keys))
    effect, sd_own = st.mean(eff), st.stdev(eff)
    n_real, rate = 20, 5                     # participants we can realistically get; new participants per week
    weeks = lambda n: math.ceil(n / rate) + 1   # each participant needs two consecutive weeks
    mde = Z * sd_d / math.sqrt(n_real)
    n_need = math.ceil((Z * sd_d / effect) ** 2)
    n_opt = math.ceil((Z * sd_own / effect) ** 2)
    n_half = math.ceil((Z * sd_d / (effect / 2)) ** 2)
    lines += ["", "## Power", "",
              f"- expected effect ({NAME[chosen]} vs both baselines, Users 1 and 4, 20 pairs): {effect:+.3f}, its own sd {sd_own:.3f}, "
              f"higher in {sum(x > 0 for x in eff)}/20",
              f"- sd used (Inkling vs both baselines, 40 pairs, all users): {sd_d:.3f}",
              f"- MDE with {n_real} participants: {mde:.3f}",
              f"- n for the expected effect: {n_need} -> {weeks(n_need)} weeks at {rate}/week",
              f"- n with the chosen configuration's own sd: {n_opt} -> {weeks(n_opt)} weeks",
              f"- n for half the effect: {n_half} -> {weeks(n_half)} weeks"]
    nums.update(PowNReal=n_real, PowRate=rate, PowMDE=f"{mde:.2f}", PowEffect=f"{effect:.3f}", PowN=n_need,
                PowWeeks=weeks(n_need), PowHalf=f"{effect / 2:.3f}", PowNHalf=n_half, PowWeeksHalf=weeks(n_half),
                PowSdOwn=f"{sd_own:.2f}", PowNOpt=n_opt, PowWeeksOpt=weeks(n_opt), PowWins=sum(x > 0 for x in eff))

    # ---------------------------------------------------------------- pilot
    lines += ["", "## Pilot", ""]
    prow = []
    for p in pilot:
        r = p["run"]
        online = {k: (p[k] if k in ("tastiness", "prep_min", "shop_min", "price_usd") else r[k]) for k in ALL}
        s_on = score(online, weights[p["user"]], anc, ALL)
        s_off = score(r, weights[p["user"]], anc, ALL)
        lines.append(f"- {p['user_id']} cooked {NAME[r['method']]} ({r['recipe'][:60]}): "
                     + ", ".join(f"{k} est {r[k]:g} / actual {p[k]:g}" for k in ("shop_min", "prep_min", "price_usd", "tastiness"))
                     + f"; model metric (offline) {s_off:.2f}, task metric (field) {s_on:.2f}")
        tag = "Adv" if r["method"] == "inkling" else "Deep"
        nums[f"Pilot{tag}Off"], nums[f"Pilot{tag}On"] = f"{s_off:.2f}", f"{s_on:.2f}"
        arm = "Advisor" if r["method"] == "inkling" else "Zero-shot DeepSeek"
        prow.append((arm, p, r, s_off, s_on))
    # one row per measured metric, estimate -> actual for each meal
    def fmt(k, x):
        return f"\\${x:.2f}" if k == "price_usd" else (f"{x:.0f}" if k in ("shop_min", "prep_min") else f"{x:g}")
    label = {"shop_min": "Shopping time (min)", "prep_min": "Cooking time (min)", "price_usd": "Cost", "tastiness": "Tastiness (0--5)"}
    trows = []
    for k in ("shop_min", "prep_min", "price_usd", "tastiness"):
        cells = []
        for arm, p, r, *_ in prow:
            cells += [fmt(k, r[k]), fmt(k, p[k])]
        trows.append(f"{label[k]} & " + " & ".join(cells) + r" \\")
    trows.append(r"\midrule")
    trows.append("Score (model metric $\\rightarrow$ task metric) & " + " & ".join(f"{s_off:.2f} & {s_on:.2f}" for *_, s_off, s_on in prow) + r" \\")
    head = " & ".join(rf"\multicolumn{{2}}{{c}}{{\hd{{{arm}: {p['user_id']}}}}}" for arm, p, *_ in prow)

    GEN.mkdir(parents=True, exist_ok=True)
    RESULTS.mkdir(parents=True, exist_ok=True)
    (GEN / "selection_rows.tex").write_text("\n".join(rows) + "\n", encoding="utf-8")
    (GEN / "comparison_rows.tex").write_text("\n".join(comp_rows) + "\n", encoding="utf-8")
    (GEN / "scenario_rows.tex").write_text("\n".join(scen_rows[:-1]) + "\n", encoding="utf-8")
    (GEN / "pilot_rows.tex").write_text("\n".join(trows) + "\n", encoding="utf-8")
    (GEN / "pilot_head.tex").write_text(head + "\n", encoding="utf-8")
    (GEN / "numbers.tex").write_text(re.sub(r"(?<![\w$])-(?=\d)", "$-$", "\n".join(rf"\newcommand{{\{k}}}{{{v}}}" for k, v in nums.items()) + "\n"), encoding="utf-8")
    (RESULTS / "RESULTS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
