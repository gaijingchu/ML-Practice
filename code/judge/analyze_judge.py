"""How well does the LLM judge's tastiness rating agree with ours?

Reads ../../results_judge/llm_tastiness.csv (from judge_tastiness.py) and our ratings in Baselines_final.xlsx.
Writes ../../results_judge/RESULTS.md, ../../final_report/generated/judge_* and ../../final_report/figures/judge_agreement.*
"""
import csv
import math
import re
import statistics as st
import sys
from pathlib import Path

import numpy as np
import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "trial"))
from analyze_trial import analyze  # noqa: E402
from load_trial import ARM_OF  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
XLSX = ROOT / "Baselines_final.xlsx"
CACHE = ROOT / "results_judge" / "llm_tastiness.csv"
RESULTS, GEN, FIG = ROOT / "results_judge", ROOT / "final_report" / "generated", ROOT / "final_report" / "figures"
GROUP = {"google": "Google Search", "deepseek": "Zero-shot DeepSeek", "inkling": "Advisor, Inkling (offline)",
         "luna_off": "Advisor, GPT-6-Luna (offline)", "luna": "Trial, GPT-6-Luna arms", "terra": "Trial, GPT-6.1-Terra arms",
         "naive": "Trial, naive DeepSeek"}


def group_of(row, method):
    if row <= 42:
        return "google" if method.startswith("Google") else "deepseek"
    if row <= 64:
        return "inkling"
    if row <= 84:
        return "luna_off"
    arm = ARM_OF[method]
    return "naive" if arm == "naive" else ("luna" if "luna" in arm else "terra")


def ranks(x):
    order = np.argsort(x, kind="mergesort")
    r = np.empty(len(x))
    xs = np.asarray(x)[order]
    i = 0
    while i < len(x):
        j = i
        while j + 1 < len(x) and xs[j + 1] == xs[i]:
            j += 1
        r[order[i:j + 1]] = (i + j) / 2 + 1
        i = j + 1
    return r


def agreement(h, l):
    h, l = np.asarray(h, float), np.asarray(l, float)
    d = l - h
    hr = np.floor(h + 0.5).astype(int)          # 3.5 counts as 4 for kappa
    k = 6
    O = np.zeros((k, k))
    for a, b in zip(hr, l.astype(int)):
        O[a, b] += 1
    E = np.outer(O.sum(1), O.sum(0)) / O.sum()
    Wq = np.array([[(i - j) ** 2 for j in range(k)] for i in range(k)]) / (k - 1) ** 2
    kappa = 1 - (Wq * O).sum() / (Wq * E).sum()
    return {"n": len(h), "rho": np.corrcoef(ranks(h), ranks(l))[0, 1], "r": np.corrcoef(h, l)[0, 1],
            "exact": np.mean(np.abs(d) <= 0.5), "within1": np.mean(np.abs(d) <= 1), "mae": np.mean(np.abs(d)),
            "bias": np.mean(d), "kappa": kappa, "human": h.mean(), "llm": l.mean()}


def main():
    ws = openpyxl.load_workbook(XLSX)["Main"]
    with open(CACHE, newline="", encoding="utf-8") as fh:
        llm = {int(r["row"]): int(r["llm_tastiness"]) for r in csv.DictReader(fh)}
    judge = next(csv.DictReader(open(CACHE, encoding="utf-8")))["judge"]
    anon_of = {ws.cell(r, 2).value: ws.cell(r, 3).value for r in range(3, 43)}
    runs = []
    for r in sorted(llm):
        method = str(ws.cell(r, 5).value).strip()
        runs.append(dict(row=r, user_id=ws.cell(r, 2).value, group=group_of(r, method), arm=ARM_OF.get(method),
                         human=float(ws.cell(r, 11).value), llm=llm[r]))
    allr = agreement([x["human"] for x in runs], [x["llm"] for x in runs])
    with open(CACHE, newline="", encoding="utf-8") as fh:
        raw = {int(r["row"]): r["raw"].lower() for r in csv.DictReader(fh)}
    bland = re.compile(r"bland|thin on flavor|minimal seasoning|seasoning is minimal|under-?seasoned|lacks? flavor|"
                       r"flavor is basic|seasoning is thin|only seasoning|flat")
    is_adv = lambda x: x["group"] in ("inkling", "luna_off", "luna", "terra")
    share = lambda sel: sum(1 for x in sel if bland.search(raw[x["row"]])) / len(sel)
    bland_adv = share([x for x in runs if is_adv(x)])
    bland_base = share([x for x in runs if x["group"] in ("google", "deepseek")])

    def sub(pred):
        sel = [x for x in runs if pred(x)]
        return agreement([x["human"] for x in sel], [x["llm"] for x in sel])

    by_source = {"Baselines (unblinded)": sub(lambda x: x["row"] <= 42), "Advisor, offline (unblinded)": sub(lambda x: 45 <= x["row"] <= 84),
                 "Trial (blinded)": sub(lambda x: x["row"] >= 90)}
    by_user = {u: sub(lambda x, u=u: x["user_id"] == u) for u in ["User 1", "User 2", "User 3", "User 4"]}
    by_group = {g: sub(lambda x, g=g: x["group"] == g) for g in GROUP}

    trial = [x for x in runs if x["row"] >= 90]
    rng = np.random.default_rng(718)
    arms, users = [x["arm"] for x in trial], [x["user_id"] for x in trial]
    fit_h = analyze(np.array([x["human"] for x in trial]), arms, users, rng, n_perm=5000)
    fit_l = analyze(np.array([x["llm"] for x in trial], float), arms, users, rng, n_perm=5000)

    fmt = lambda a: (f"n {a['n']}, Spearman {a['rho']:.2f}, Pearson {a['r']:.2f}, exact {a['exact']:.0%}, within 1 {a['within1']:.0%}, "
                     f"MAE {a['mae']:.2f}, bias (LLM - human) {a['bias']:+.2f}, weighted kappa {a['kappa']:.2f}")
    lines = [f"# LLM judge vs our tastiness ratings", "", f"Judge: {judge}, temperature 0, request and recipe text only.", "",
             f"All: {fmt(allr)}", "",
             f"Replies calling the recipe bland or under-seasoned: advisor {bland_adv:.0%}, baselines {bland_base:.0%}", "", "## By source", ""] + [f"- {k}: {fmt(v)}" for k, v in by_source.items()] + \
            ["", "## By user", ""] + [f"- {k}: {fmt(v)}" for k, v in by_user.items()] + \
            ["", "## By method: mean rating", "", "| Method | n | Human | LLM |", "|---|---|---|---|"] + \
            [f"| {GROUP[g]} | {a['n']} | {a['human']:.2f} | {a['llm']:.2f} |" for g, a in by_group.items()] + \
            ["", "## Module 2 contrast on tastiness (user fixed effects, randomization p, 5000 permutations)", "",
             f"- human: Luna - Terra {fit_h['con'][1]:+.2f} (p {fit_h['con_p'][1]:.3f}), advisor - naive {fit_h['con'][0]:+.2f} (p {fit_h['con_p'][0]:.3f})",
             f"- LLM:   Luna - Terra {fit_l['con'][1]:+.2f} (p {fit_l['con_p'][1]:.3f}), advisor - naive {fit_l['con'][0]:+.2f} (p {fit_l['con_p'][0]:.3f})"]
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "RESULTS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))

    # LaTeX
    pv = lambda p: "<0.001" if p < 0.001 else f"{p:.3f}"
    nums = {"JudgeModel": judge.split("/")[-1].replace("claude-sonnet-5.5", "Claude Sonnet 5.5"), "JudgeN": allr["n"],
            "JudgeRho": f"{allr['rho']:.2f}", "JudgeExact": f"{allr['exact'] * 100:.0f}\\%", "JudgeWithin": f"{allr['within1'] * 100:.0f}\\%",
            "JudgeKappa": f"{allr['kappa']:.2f}", "JudgeBias": f"{allr['bias']:+.2f}", "JudgeMAE": f"{allr['mae']:.2f}",
            "JudgeTrialRho": f"{by_source['Trial (blinded)']['rho']:.2f}",
            "JudgeBlandAdv": f"{bland_adv * 100:.0f}\\%", "JudgeBlandBase": f"{bland_base * 100:.0f}\\%",
            "JudgeBaseRho": f"{by_source['Baselines (unblinded)']['rho']:.2f}",
            "JudgeLTHuman": f"{fit_h['con'][1]:+.2f}", "JudgeLTHumanP": pv(fit_h['con_p'][1]),
            "JudgeLTLLM": f"{fit_l['con'][1]:+.2f}", "JudgeLTLLMP": pv(fit_l['con_p'][1]),
            "JudgeANHuman": f"{fit_h['con'][0]:+.2f}", "JudgeANHumanP": pv(fit_h['con_p'][0]),
            "JudgeANLLM": f"{fit_l['con'][0]:+.2f}", "JudgeANLLMP": pv(fit_l['con_p'][0])}
    tex = lambda t: re.sub(r"(?<![\w$])-(?=\d)", "$-$", t)
    GEN.mkdir(parents=True, exist_ok=True)
    (GEN / "judge_numbers.tex").write_text(tex("\n".join(rf"\newcommand{{\{k}}}{{{v}}}" for k, v in nums.items()) + "\n"), encoding="utf-8")
    row = lambda name, a: (f"{name} & {a['n']} & {a['rho']:.2f} & {a['exact'] * 100:.0f}\\% & {a['within1'] * 100:.0f}\\% & "
                           f"{a['kappa']:.2f} & {a['bias']:+.2f} \\\\")
    rows = [row(k, v) for k, v in by_source.items()] + [r"\midrule"] + [row(k, v) for k, v in by_user.items()] + \
           [r"\midrule", row(r"\textbf{All}", allr)]
    (GEN / "judge_rows.tex").write_text(tex("\n".join(rows) + "\n"), encoding="utf-8")
    mrows = [f"{GROUP[g]} & {a['n']} & {a['human']:.2f} & {a['llm']:.2f} \\\\" for g, a in by_group.items()]
    (GEN / "judge_method_rows.tex").write_text(tex("\n".join(mrows) + "\n"), encoding="utf-8")

    # figure: how often each pair of ratings occurs
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    FIG.mkdir(parents=True, exist_ok=True)
    M = np.zeros((6, 6), int)
    for x in runs:
        M[int(math.floor(x["human"] + 0.5)), x["llm"]] += 1
    fig, ax = plt.subplots(figsize=(3.4, 3.0))
    ax.imshow(M, cmap="Greens", origin="lower")
    for i in range(6):
        for j in range(6):
            if M[i, j]:
                ax.text(j, i, M[i, j], ha="center", va="center", fontsize=8, color="white" if M[i, j] > M.max() / 2 else "#202124")
    ax.set_xlabel("LLM judge", fontsize=8.5)
    ax.set_ylabel("Our rating (3.5 counted as 4)", fontsize=8.5)
    ax.set_xticks(range(6)); ax.set_yticks(range(6)); ax.tick_params(labelsize=8)
    fig.tight_layout()
    for ext in ("pdf", "png"):
        fig.savefig(FIG / f"judge_agreement.{ext}", dpi=220)


if __name__ == "__main__":
    main()
