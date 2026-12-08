"""Prices: how close are LLM estimates to human-verified prices, and do our results hold with consistent estimates?

Two sheets of Baselines_final.xlsx are used.
  *LLM validation (price)*: 15 recipes whose cost a human worked out from online store prices, for the amount the
  recipe uses (not whole packages).
  *Main with consistent LLM price*: one LLM, no web search, one prompt, re-estimated the price of all 128 rated runs;
  column K is the cost of the amount used.

1. Validation. Each validated dish is matched to its row of Main by its text (the full recipe text, or for short names
   the row of the same user whose title and summary contain every word of the name; on a tie, the row the sheet's
   Recipe ID points at). The sheet price is compared only where it is the run's own (rows 75-84 repeat other rows'
   prices, see the final report), the consistent estimate everywhere.
2. Robustness. The price of every run is replaced by the consistent estimate, the anchors are recomputed from the 40
   baseline runs, and the offline comparison, the offline screen and the Module 2 contrasts are computed again.

Writes ../../results_price/RESULTS.md, ../../final_report/generated/price_* and ../../final_report/figures/price_validation.*
"""
import re
import statistics as st
import sys
from pathlib import Path

import numpy as np
import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "field"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "trial"))
from analyze_field import anchors, score  # noqa: E402
from analyze_trial import KEYS, analyze  # noqa: E402
from load_field import ADVISORS, METHODS, METRICS, NAME, USERS, XLSX  # noqa: E402
from load_trial import load as load_trial  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
RESULTS, GEN, FIG = ROOT / "results_price", ROOT / "final_report" / "generated", ROOT / "final_report" / "figures"
COPIED_PRICE_ROWS = range(75, 85)     # User 4's offline GPT-6-Luna rows: their price cells repeat rows 104-113
ALL = [k for k, *_ in METRICS]
SUBSET4 = ["tastiness", "nutrition", "diet_violation", "decide_min"]


def resolve_ids(ws, col, rows):
    """Recipe IDs are typed numbers or formulas like '=A84+1'; follow the chain."""
    out = {}
    for r in rows:
        v = ws.cell(r, col).value
        if isinstance(v, (int, float)):
            out[r] = int(v)
        elif isinstance(v, str) and re.fullmatch(r"=[A-Z]+(\d+)\+1", v):
            prev = int(re.fullmatch(r"=[A-Z]+(\d+)\+1", v).group(1))
            out[r] = out[prev] + 1 if prev in out else None
        else:
            out[r] = None
    return out


def words(text):
    return set(re.findall(r"[a-z]+", text.lower()))


def load_prices():
    wb = openpyxl.load_workbook(XLSX)
    main, cons, val = wb["Main"], wb["Main with consistent LLM price "], wb["LLM validation (price)"]
    rows = [r for r in range(3, 138) if main.cell(r, 2).value]
    consistent = {r: float(cons.cell(r, 11).value) for r in rows}
    assert all(cons.cell(r, 6).value == main.cell(r, 6).value for r in rows), "the two sheets must hold the same recipes"
    rid = resolve_ids(main, 1, range(3, 138))
    row_of_id = {v: r for r, v in rid.items() if v is not None}
    vid = resolve_ids(val, 5, range(2, 17))
    matched = []
    for vr in range(2, 17):
        user, text, human = val.cell(vr, 1).value, " ".join(str(val.cell(vr, 2).value).split()), float(val.cell(vr, 4).value)
        mine = [r for r in rows if main.cell(r, 2).value == user]
        exact = [r for r in mine if " ".join(str(main.cell(r, 6).value).split()) == text]
        if exact:
            row = exact[0]
        else:
            name = words(text)
            cover = {r: len(name & words(str(main.cell(r, 6).value)[:300])) / len(name) for r in mine}
            best = max(cover.values())
            tied = [r for r in mine if cover[r] == best]
            pointed = row_of_id.get(vid[vr])
            row = pointed if pointed in tied else tied[0]
        matched.append(dict(user=user, name=text.split(".")[0][:60], row=row, sheet_id_row=row_of_id.get(vid[vr]), human=human,
                            sheet=float(main.cell(row, 10).value) if isinstance(main.cell(row, 10).value, (int, float)) else None,
                            consistent=consistent[row]))
    return matched, consistent


def errors(pairs):
    h = np.array([p[0] for p in pairs], float)
    e = np.array([p[1] for p in pairs], float)
    rel = np.abs(e - h) / h
    return {"n": len(h), "mae": np.mean(np.abs(e - h)), "mdape": np.median(rel), "within20": np.mean(rel <= 0.2),
            "r": np.corrcoef(h, e)[0, 1], "ratio": np.mean(e / h)}


def offline_results(runs, weights, anc):
    by = {(r["user"], r["index"], r["method"]): r for r in runs}
    out = {}
    sc = {m: [] for m in ("google", "deepseek", "inkling")}
    for user in USERS:
        for i in range(1, 6):
            for m in sc:
                sc[m].append(score(by[(user, i, m)], weights[user], anc, ALL))
    out["mean"] = {m: st.mean(v) for m, v in sc.items()}
    out["wins_goo"] = sum(a > b for a, b in zip(sc["inkling"], sc["google"]))
    out["wins_deep"] = sum(a > b for a, b in zip(sc["inkling"], sc["deepseek"]))
    sel = {}
    for user, keys in (("koala", ALL), ("hamster", SUBSET4)):
        for m in METHODS:
            sel[(user, m)] = st.mean(score(by[(user, i, m)], weights[user], anc, keys) for i in range(1, 6))
    pooled = {m: (sel[("koala", m)] + sel[("hamster", m)]) / 2 for m in METHODS}
    out["chosen"] = max(ADVISORS, key=lambda m: pooled[m])
    out["chosen_score"] = pooled[out["chosen"]]
    out["user1"] = {m: sel[("koala", m)] for m in METHODS}
    return out


def trial_results(trial, weights, anc, rng):
    y = np.array([score(t, weights[t["user"]], anc, KEYS) for t in trial])
    return analyze(y, [t["arm"] for t in trial], [t["user_id"] for t in trial], rng, n_perm=5000)


def main():
    matched, consistent = load_prices()
    lines = ["# Prices", "", "## Validated dishes and the row each one is matched to", "",
             "| User | Dish | Row | Row the sheet's ID points at | Human | Sheet price | Consistent |", "|---|---|---|---|---|---|---|"]
    for m in matched:
        lines.append(f"| {m['user']} | {m['name']} | {m['row']} | {m['sheet_id_row']} | {m['human']:.2f} | {m['sheet']} | {m['consistent']:.2f} |")
    own = [m for m in matched if m["row"] not in COPIED_PRICE_ROWS]
    sets = {"Sheet price": errors([(m["human"], m["sheet"]) for m in own]),
            "Consistent, same dishes": errors([(m["human"], m["consistent"]) for m in own]),
            "Consistent, all dishes": errors([(m["human"], m["consistent"]) for m in matched])}
    lines += ["", "## Error against the human-verified price", "", "| Estimate | n | MAE ($) | Median abs. error | Within 20% | r | Mean ratio |",
              "|---|---|---|---|---|---|---|"]
    for k, a in sets.items():
        lines.append(f"| {k} | {a['n']} | {a['mae']:.2f} | {a['mdape']:.0%} | {a['within20']:.0%} | {a['r']:.2f} | {a['ratio']:.2f} |")

    # ---------------------------------------------------------------- robustness: consistent prices everywhere
    trial, offline, weights = load_trial()
    rng = np.random.default_rng(718)
    anc0 = anchors(offline)
    base = {"offline": offline_results(offline, weights, anc0), "trial": trial_results(trial, weights, anc0, rng), "anc": anc0}
    for r in offline + trial:
        r["sheet_price"] = r["price_usd"]
        r["price_usd"] = consistent[r["row"]]
    anc1 = anchors(offline)
    new = {"offline": offline_results(offline, weights, anc1), "trial": trial_results(trial, weights, anc1, rng), "anc": anc1}
    lines += ["", "## Results with the sheet prices and with the consistent prices", "",
              f"Price anchors (best, worst): sheet {anc0['price_usd']}, consistent {anc1['price_usd']}", ""]
    rob = []

    def add(label, f, tex_label=None):
        a, b = f(base), f(new)
        lines.append(f"- {label}: {a} | {b}")
        rob.append(f"{tex_label or label} & {a} & {b} \\\\")

    def mean_price(x_runs):
        return {m: st.mean(r["price_usd"] for r in x_runs if r["method"] == m) for m in ("inkling", "deepseek", "google")}
    sheet_prices = {m: st.mean(r["sheet_price"] for r in offline if r["method"] == m) for m in ("inkling", "deepseek", "google")}
    cons_prices = mean_price(offline)
    lines.append(f"- Mean price, advisor / DeepSeek / Google: " + " / ".join(f"{sheet_prices[m]:.2f}" for m in sheet_prices)
                 + " | " + " / ".join(f"{cons_prices[m]:.2f}" for m in cons_prices))
    rob.append("Offline mean price (\\$): advisor / DeepSeek / Google & " + " / ".join(f"{sheet_prices[m]:.2f}" for m in sheet_prices)
               + " & " + " / ".join(f"{cons_prices[m]:.2f}" for m in cons_prices) + " \\\\")
    add("Offline model metric: Inkling advisor / DeepSeek / Google",
        lambda x: " / ".join(f"{x['offline']['mean'][m]:.2f}" for m in ("inkling", "deepseek", "google")),
        "Offline: advisor (Inkling) / DeepSeek / Google")
    add("Advisor beats Google / DeepSeek (of 20)", lambda x: f"{x['offline']['wins_goo']} / {x['offline']['wins_deep']}",
        "Requests where the advisor beats Google / DeepSeek")
    add("Offline screen: chosen configuration (mean)", lambda x: f"{NAME[x['offline']['chosen']].replace('Harness + ', '+ ').replace('Codex + ', 'Codex + ')} ({x['offline']['chosen_score']:.2f})",
        "Offline screen: chosen configuration")
    add("User 1: Codex + Luna / Inkling", lambda x: f"{x['offline']['user1']['codex_luna']:.2f} / {x['offline']['user1']['inkling']:.2f}",
        "User 1: Codex + GPT-6-Luna / Inkling")
    pv = lambda p: "<0.001" if p < 0.001 else f"{p:.3f}"
    add("Trial: GPT-6-Luna - GPT-6.1-Terra (p)", lambda x: f"{x['trial']['con'][1]:+.3f} ({pv(x['trial']['con_p'][1])})",
        "Trial: GPT-6-Luna $-$ GPT-6.1-Terra ($p$)")
    add("Trial: Codex - DeepSeek Harness (p)", lambda x: f"{x['trial']['con'][2]:+.3f} ({pv(x['trial']['con_p'][2])})",
        "Trial: Codex $-$ DeepSeek Harness ($p$)")
    add("Trial: advisor - naive (p)", lambda x: f"{x['trial']['con'][0]:+.3f} ({pv(x['trial']['con_p'][0])})",
        "Trial: advisor $-$ naive DeepSeek ($p$)")

    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "RESULTS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))

    tex = lambda t: re.sub(r"(?<![\w$])-(?=\d)", "$-$", t)
    a_s, a_c = sets["Sheet price"], sets["Consistent, all dishes"]
    nums = {"PriceN": a_c["n"], "PriceOwnN": a_s["n"],
            "PriceSheetMAE": f"{a_s['mae']:.2f}", "PriceSheetWithin": f"{a_s['within20'] * 100:.0f}\\%", "PriceSheetR": f"{a_s['r']:.2f}",
            "PriceConsMAE": f"{a_c['mae']:.2f}", "PriceConsWithin": f"{a_c['within20'] * 100:.0f}\\%", "PriceConsR": f"{a_c['r']:.2f}",
            "PriceConsRatio": f"{(1 - a_c['ratio']) * 100:.0f}\\%",
            "PriceConsSameMAE": f"{sets['Consistent, same dishes']['mae']:.2f}",
            "PriceConsSameWithin": f"{sets['Consistent, same dishes']['within20'] * 100:.0f}\\%",
            "PriceMismatched": sum(1 for m in matched if m["sheet_id_row"] != m["row"])}
    # whole-package checkout and cost per portion of the first advisor and the baselines, from the consistent sheet
    cons_ws = openpyxl.load_workbook(XLSX)["Main with consistent LLM price "]
    for m, tag in (("inkling", "Adv"), ("deepseek", "Deep"), ("google", "Goo")):
        rows_m = [r["row"] for r in offline if r["method"] == m]
        nums[f"PriceCheckout{tag}"] = f"{st.mean(float(cons_ws.cell(r, 12).value) for r in rows_m):.0f}"
        nums[f"PricePortion{tag}"] = f"{st.mean(float(cons_ws.cell(r, 13).value) for r in rows_m):.2f}"
        nums[f"PriceUsed{tag}"] = f"{cons_prices[m]:.2f}"
    nums.update(PriceAdvCons=f"{new['offline']['mean']['inkling']:.2f}", PriceDeepCons=f"{new['offline']['mean']['deepseek']:.2f}",
                PriceGooCons=f"{new['offline']['mean']['google']:.2f}", PriceLTCons=f"{new['trial']['con'][1]:+.3f}",
                PriceLTConsP=pv(new['trial']['con_p'][1]))
    GEN.mkdir(parents=True, exist_ok=True)
    (GEN / "price_numbers.tex").write_text(tex("\n".join(rf"\newcommand{{\{k}}}{{{v}}}" for k, v in nums.items()) + "\n"), encoding="utf-8")
    vrows = [f"{k} & {a['n']} & {a['mae']:.2f} & {a['mdape'] * 100:.0f}\\% & {a['within20'] * 100:.0f}\\% & {a['r']:.2f} & {a['ratio']:.2f} \\\\"
             for k, a in sets.items()]
    (GEN / "price_val_rows.tex").write_text(tex("\n".join(vrows) + "\n"), encoding="utf-8")
    (GEN / "price_robust_rows.tex").write_text(tex("\n".join(rob) + "\n"), encoding="utf-8")

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    FIG.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 2, figsize=(6.6, 3.0), sharey=True)
    for ax, (title, pts, col) in zip(axes, [("Sheet price", [(m["human"], m["sheet"]) for m in own], "#EB6834"),
                                             ("Consistent LLM estimate", [(m["human"], m["consistent"]) for m in matched], "#2E9B5F")]):
        lim = 30
        xs = np.linspace(0, lim, 50)
        ax.fill_between(xs, xs * 0.8, xs * 1.2, color="#E8EAED", label="within 20%")
        ax.plot(xs, xs, color="#9AA0A6", lw=1)
        ax.scatter([p[0] for p in pts], [p[1] for p in pts], s=26, color=col, zorder=3)
        ax.set_xlim(0, lim); ax.set_ylim(0, lim)
        ax.set_title(f"{title} (n={len(pts)})", fontsize=9)
        ax.set_xlabel("Human-verified price (US$)", fontsize=8.5)
        ax.tick_params(labelsize=8)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    axes[0].set_ylabel("LLM estimate (US$)", fontsize=8.5)
    axes[0].legend(fontsize=7.5, frameon=False, loc="upper left")
    fig.tight_layout()
    for ext in ("pdf", "png"):
        fig.savefig(FIG / f"price_validation.{ext}", dpi=220)


if __name__ == "__main__":
    main()
