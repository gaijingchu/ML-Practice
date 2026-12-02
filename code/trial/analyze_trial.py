"""Module 2 (causal inference): what does each arm of the blinded, randomized trial do to the user's score?

Outcome: the model metric of code/field (fixed anchors from the 40 baseline runs, each user's own weights), on the six
metrics recorded for every trial run. Nutrition is left out because the trial recipes have no Ofcom score.

Estimator: OLS of the outcome on arm and user (user fixed effects, because the arm was randomized within each user and
users differ a lot in level). Estimated marginal means (EMM) average the user effects with equal weight, so every arm
is compared as if each user had tried it equally often.

Inference: a randomization test. Under the sharp null that the arm changes nothing, any reshuffle of the arm labels
within a user was as likely as the one we got, so we permute labels within user, refit, and count how often a
contrast is at least as large as the observed one. Classical and HC3 standard errors are reported next to it.

Writes ../../results_trial/RESULTS.md, ../../final_report/generated/trial_*.tex and ../../final_report/figures/trial_emm.*
"""
import math
import re
import statistics as st
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "field"))
from analyze_field import anchors, score  # noqa: E402
from load_trial import ARM_NAME, ARMS, load  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
RESULTS, GEN, FIG = ROOT / "results_trial", ROOT / "final_report" / "generated", ROOT / "final_report" / "figures"
KEYS = ["shop_min", "prep_min", "price_usd", "tastiness", "diet_violation", "decide_min"]
N_PERM, SEED = 20000, 718
ADVISORS = ARMS[:4]
CONTRASTS = {   # name: weights over ARMS (codex_luna, dsh_luna, codex_terra, dsh_terra, naive)
    "Advisor (any) - naive": [0.25, 0.25, 0.25, 0.25, -1],
    "GPT-6-Luna - GPT-6.1-Terra": [0.5, 0.5, -0.5, -0.5, 0],
    "Codex - DeepSeek Harness": [0.5, -0.5, 0.5, -0.5, 0],
    "Codex + Luna - DeepSeek H. + Luna": [1, -1, 0, 0, 0],
    "GPT-6-Luna arms - naive": [0.5, 0.5, 0, 0, -1],
}


def design(arms, users, ulist):
    X = [np.ones(len(arms))]
    X += [np.array([a == k for a in arms], float) for k in ARMS[1:]]
    X += [np.array([u == k for u in users], float) for k in ulist[1:]]
    return np.column_stack(X)


def fit(y, arms, users, ulist):
    X = design(arms, users, ulist)
    XtX_inv = np.linalg.pinv(X.T @ X)
    b = XtX_inv @ X.T @ y
    resid = y - X @ b
    n, p = X.shape
    s2 = resid @ resid / (n - p)
    h = np.einsum("ij,jk,ik->i", X, XtX_inv, X)
    meat = (X * (resid / (1 - h))[:, None] ** 2).T @ X
    return b, s2 * XtX_inv, XtX_inv @ meat @ XtX_inv, resid, n - p


def emm_matrix(ulist):
    """Rows: one L-vector per arm, so EMM = L @ b (user effects averaged with equal weight)."""
    k, u = len(ARMS), len(ulist)
    L = np.zeros((k, 1 + (k - 1) + (u - 1)))
    L[:, 0] = 1
    for i in range(1, k):
        L[i, i] = 1
    L[:, k:] = 1 / u
    return L


def analyze(y, arms, users, rng, n_perm=N_PERM):
    ulist = sorted(set(users))
    L = emm_matrix(ulist)
    b, V, V3, resid, df = fit(y, arms, users, ulist)
    emm = L @ b
    out = {"emm": emm, "emm_se": np.sqrt(np.diag(L @ V @ L.T)), "sd_resid": math.sqrt(resid @ resid / df), "df": df}
    C = np.array(list(CONTRASTS.values()))
    est = C @ emm
    CL = C @ L
    out["con"] = est
    out["con_se"] = np.sqrt(np.diag(CL @ V @ CL.T))
    out["con_se3"] = np.sqrt(np.diag(CL @ V3 @ CL.T))
    # omnibus: spread of the five EMMs
    stat0 = np.var(emm)
    # randomization test: permute arms within user
    idx = {u: [i for i, x in enumerate(users) if x == u] for u in ulist}
    arms = np.array(arms)
    exceed, exceed_omni = np.zeros(len(C)), 0
    for _ in range(n_perm):
        perm = arms.copy()
        for u, ii in idx.items():
            perm[ii] = rng.permutation(arms[ii])
        bp = fit(y, list(perm), users, ulist)[0]
        ep = L @ bp
        exceed += np.abs(C @ ep) >= np.abs(est) - 1e-12
        exceed_omni += np.var(ep) >= stat0 - 1e-12
    out["con_p"] = (1 + exceed) / (1 + n_perm)
    out["omni_p"] = (1 + exceed_omni) / (1 + n_perm)
    return out


def zscore_outcome(trial, weights):
    """The composite used on the presentation slide: z-score each metric over the 48 runs, user-weighted mean."""
    sign = {"shop_min": -1, "prep_min": -1, "price_usd": -1, "tastiness": 1, "diet_violation": -1, "decide_min": -1}
    z = {}
    for k in KEYS:
        v = np.array([t[k] for t in trial], float) * sign[k]
        z[k] = np.zeros(len(v)) if v.std() == 0 else (v - v.mean()) / v.std(ddof=1)
    return np.array([sum(weights[t["user"]][k] * z[k][i] for k in KEYS) / sum(weights[t["user"]][k] for k in KEYS)
                     for i, t in enumerate(trial)])


def main():
    trial, offline, weights = load()
    anc = anchors(offline)
    rng = np.random.default_rng(SEED)
    arms = [t["arm"] for t in trial]
    users = [t["user_id"] for t in trial]
    y = np.array([score(t, weights[t["user"]], anc, KEYS) for t in trial])
    main_fit = analyze(y, arms, users, rng)

    lines = ["# Module 2: blinded randomized trial", "",
             f"{len(trial)} runs, 4 users x 12. Outcome: model metric on {', '.join(KEYS)} (no nutrition).",
             f"Randomization test with {N_PERM} within-user permutations (seed {SEED}).", "",
             "## Runs per arm and user", "", "| Arm | " + " | ".join(sorted(set(users))) + " | Total |", "|---|---|---|---|---|---|"]
    counts = {}
    for a in ARMS:
        row = [sum(1 for t in trial if t["arm"] == a and t["user_id"] == u) for u in sorted(set(users))]
        counts[a] = row
        lines.append(f"| {ARM_NAME[a]} | " + " | ".join(map(str, row)) + f" | {sum(row)} |")
    raw_mean = {a: st.mean(y[i] for i, t in enumerate(trial) if t["arm"] == a) for a in ARMS}
    lines += ["", "## Estimated marginal means (model metric, higher is better)", "",
              "| Arm | n | Raw mean | EMM | SE |", "|---|---|---|---|---|"]
    for i, a in enumerate(ARMS):
        lines.append(f"| {ARM_NAME[a]} | {sum(counts[a])} | {raw_mean[a]:.3f} | {main_fit['emm'][i]:.3f} | {main_fit['emm_se'][i]:.3f} |")
    lines += ["", f"Omnibus randomization p (spread of the five EMMs): {main_fit['omni_p']:.4f}",
              f"Residual SD (within user, after arm): {main_fit['sd_resid']:.3f} on {main_fit['df']} df", "",
              "## Contrasts", "", "| Contrast | Estimate | SE | HC3 SE | 95% CI (classical) | Randomization p |", "|---|---|---|---|---|---|"]
    T = 2.0  # ~t(39, 0.975) = 2.02
    for j, name in enumerate(CONTRASTS):
        e, s, s3, p = main_fit["con"][j], main_fit["con_se"][j], main_fit["con_se3"][j], main_fit["con_p"][j]
        lines.append(f"| {name} | {e:+.3f} | {s:.3f} | {s3:.3f} | [{e - 2.02 * s:+.3f}, {e + 2.02 * s:+.3f}] | {p:.4f} |")

    # per-metric effects, in the metric's own unit
    lines += ["", "## Per metric: EMM in the metric's unit, and the Luna - Terra contrast", "",
              "| Metric | " + " | ".join(ARM_NAME[a] for a in ARMS) + " | Luna - Terra | p |", "|" + "---|" * (len(ARMS) + 3)]
    per_metric = {}
    for k in ["tastiness", "prep_min", "shop_min", "price_usd", "decide_min"]:
        yk = np.array([t[k] for t in trial], float)
        fk = analyze(yk, arms, users, rng, n_perm=5000)
        per_metric[k] = fk
        lines.append(f"| {k} | " + " | ".join(f"{v:.2f}" for v in fk["emm"]) + f" | {fk['con'][1]:+.2f} | {fk['con_p'][1]:.3f} |")

    # robustness
    robust = {}
    yz = zscore_outcome(trial, weights)
    robust["z-score composite (slide)"] = analyze(yz, arms, users, rng, n_perm=5000)
    keep = [i for i, t in enumerate(trial) if t["user_id"] != "User 3"]
    robust["without User 3 (app's own estimates, auto-picked)"] = analyze(y[keep], [arms[i] for i in keep], [users[i] for i in keep], rng, n_perm=5000)
    yt = np.array([t["tastiness"] for t in trial], float)
    robust["tastiness only (blinded rating)"] = per_metric["tastiness"]
    lines += ["", "## Robustness: EMMs and the two main contrasts under other choices", "",
              "| Variant | " + " | ".join(ARM_NAME[a] for a in ARMS) + " | Luna - Terra (p) | Advisor - naive (p) |", "|" + "---|" * (len(ARMS) + 3)]
    for name, f in robust.items():
        lines.append(f"| {name} | " + " | ".join(f"{v:+.3f}" if 'z-score' in name else f"{v:.3f}" for v in f["emm"])
                     + f" | {f['con'][1]:+.3f} ({f['con_p'][1]:.3f}) | {f['con'][0]:+.3f} ({f['con_p'][0]:.3f}) |")

    # power for a follow-up comparison of the two harnesses and of the two models
    sd = main_fit["sd_resid"]
    Z = 1.959964 + 0.841621
    harness = abs(main_fit["con"][2])
    luna_terra = abs(main_fit["con"][1])
    n_per_arm = lambda d: math.ceil(2 * (Z * sd / d) ** 2)
    lines += ["", "## Power (two-arm comparison, 5% two-sided, 80% power, residual SD within user)", "",
              f"- Luna vs Terra difference {luna_terra:.3f}: {n_per_arm(luna_terra)} runs per arm",
              f"- Codex vs DeepSeek Harness difference {harness:.3f}: {n_per_arm(harness)} runs per arm",
              f"- MDE with 24 runs per arm (our 48 runs split two ways): {Z * sd * math.sqrt(2 / 24):.3f}"]

    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "RESULTS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    write_tex(main_fit, per_metric, robust, counts, raw_mean, sd, n_per_arm, luna_terra, harness, Z)
    short = {"codex_luna": "Codex + Luna", "dsh_luna": "DSH + Luna", "codex_terra": "Codex + Terra",
             "dsh_terra": "DSH + Terra", "naive": "Naive DeepSeek"}
    run_rows = []
    for i, t in enumerate(sorted(trial, key=lambda t: (t["user_id"], t["row"]))):
        m, sec = divmod(round(t["decide_min"] * 60), 60)
        scen = t["scenario"] if len(t["scenario"]) <= 46 else t["scenario"][:44].rstrip(" ,.") + "..."
        scen = scen.replace("&", r"\&").replace("%", r"\%").replace("$", r"\$")
        run_rows.append(f"{t['row']} & {t['user_id']} & {scen} & {short[t['arm']]} & {t['shop_min']:.0f} & {t['prep_min']:.0f} & "
                        f"{t['price_usd']:.2f} & {t['tastiness']:.0f} & {t['diet_violation']:.0f} & {m}:{sec:02d} & "
                        f"{score(t, weights[t['user']], anc, KEYS):.2f} \\\\")
    (GEN / "trial_run_rows.tex").write_text(tex_minus("\n".join(run_rows) + "\n"), encoding="utf-8")
    plot(main_fit, counts)


def tex_minus(text):
    """A leading minus of a number becomes a math minus, so LaTeX prints a real minus sign."""
    return re.sub(r"(?<![\w$])-(?=\d)", "$-$", text)


def fmt_p(p):
    return "<0.001" if p < 0.001 else f"{p:.3f}"


def write_tex(f, per_metric, robust, counts, raw_mean, sd, n_per_arm, luna_terra, harness, Z):
    GEN.mkdir(parents=True, exist_ok=True)
    nums = {"TrialN": sum(sum(v) for v in counts.values()), "TrialPerm": f"{N_PERM:,}".replace(",", "{,}"),
            "TrialOmniP": fmt_p(f["omni_p"]), "TrialSd": f"{sd:.3f}",
            "TrialNLunaTerra": n_per_arm(luna_terra), "TrialNHarness": f"{n_per_arm(harness):,}".replace(",", "{,}"),
            "TrialMDE": f"{Z * sd * math.sqrt(2 / 24):.3f}"}
    tags = ["AdvNaive", "LunaTerra", "Harness", "CodexLunaVsDshLuna", "LunaNaive"]
    for j, tag in enumerate(tags):
        e, s = f["con"][j], f["con_se"][j]
        nums[f"Trial{tag}"] = f"{e:+.3f}"
        nums[f"Trial{tag}Lo"] = f"{e - 2.02 * s:+.3f}"
        nums[f"Trial{tag}Hi"] = f"{e + 2.02 * s:+.3f}"
        nums[f"Trial{tag}P"] = fmt_p(f["con_p"][j])
    for i, a in enumerate(ARMS):
        key = a.replace("_", " ").title().replace(" ", "")
        nums[f"Emm{key}"] = f"{f['emm'][i]:.3f}"
    for k, tag in (("tastiness", "Taste"), ("prep_min", "Prep"), ("price_usd", "Price"), ("shop_min", "Shop"), ("decide_min", "Decide")):
        nums[f"LT{tag}"] = f"{per_metric[k]['con'][1]:+.2f}"
        nums[f"LT{tag}P"] = fmt_p(per_metric[k]["con_p"][1])
    (GEN / "trial_numbers.tex").write_text(tex_minus("\n".join(rf"\newcommand{{\{k}}}{{{v}}}" for k, v in nums.items()) + "\n"), encoding="utf-8")

    ulist = ["User 1", "User 2", "User 3", "User 4"]
    rows = []
    for i, a in enumerate(ARMS):
        rows.append(f"{ARM_NAME[a]} & " + " & ".join(map(str, counts[a])) + f" & {sum(counts[a])} & {raw_mean[a]:.2f} & "
                    rf"\textbf{{{f['emm'][i]:.2f}}} & {f['emm_se'][i]:.2f} \\" if i < 2 else
                    f"{ARM_NAME[a]} & " + " & ".join(map(str, counts[a])) + f" & {sum(counts[a])} & {raw_mean[a]:.2f} & "
                    f"{f['emm'][i]:.2f} & {f['emm_se'][i]:.2f} \\\\")
        if a == "dsh_terra":
            rows.append(r"\midrule")
    (GEN / "trial_emm_rows.tex").write_text(tex_minus("\n".join(rows) + "\n"), encoding="utf-8")

    crow = []
    for j, name in enumerate(CONTRASTS):
        e, s, s3 = f["con"][j], f["con_se"][j], f["con_se3"][j]
        crow.append(f"{name.replace(' - ', ' $-$ ')} & {e:+.3f} & [{e - 2.02 * s:+.3f}, {e + 2.02 * s:+.3f}] & {s3:.3f} & {fmt_p(f['con_p'][j])} \\\\")
    (GEN / "trial_contrast_rows.tex").write_text(tex_minus("\n".join(crow) + "\n"), encoding="utf-8")

    label = {"tastiness": "Tastiness (0--5)", "prep_min": "Cooking time (min)", "shop_min": "Shopping time (min)",
             "price_usd": r"Price (\$)", "decide_min": "Time to decision (min)"}
    mrow = []
    for k, fk in per_metric.items():
        mrow.append(f"{label[k]} & " + " & ".join(f"{v:.2f}" for v in fk["emm"]) + f" & {fk['con'][1]:+.2f} & {fmt_p(fk['con_p'][1])} \\\\")
    (GEN / "trial_metric_rows.tex").write_text(tex_minus("\n".join(mrow) + "\n"), encoding="utf-8")

    rrow = []
    for name, fr in robust.items():
        rrow.append(f"{name} & " + " & ".join(f"{v:+.2f}" if "z-score" in name else f"{v:.2f}" for v in fr["emm"])
                    + f" & {fr['con'][1]:+.2f} ({fmt_p(fr['con_p'][1])}) & {fr['con'][0]:+.2f} ({fmt_p(fr['con_p'][0])}) \\\\")
    (GEN / "trial_robust_rows.tex").write_text(tex_minus("\n".join(rrow) + "\n"), encoding="utf-8")


def plot(f, counts):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    FIG.mkdir(parents=True, exist_ok=True)
    color = {"codex_luna": "#1B6B34", "dsh_luna": "#2E9B5F", "codex_terra": "#2A78D6", "dsh_terra": "#7FB0EA", "naive": "#9AA0A6"}
    fig, ax = plt.subplots(figsize=(6.4, 2.6))
    for i, a in enumerate(ARMS):
        yv = len(ARMS) - 1 - i
        e, s = f["emm"][i], f["emm_se"][i]
        ax.errorbar(e, yv, xerr=2.02 * s, fmt="o", color=color[a], ecolor=color[a], elinewidth=2, capsize=3, markersize=7)
        ax.text(e + 2.02 * s + 0.01, yv, f"{e:.2f}", va="center", fontsize=8.5, color="#202124")
    ax.set_yticks(range(len(ARMS)))
    ax.set_yticklabels([f"{ARM_NAME[a]}  (n={sum(counts[a])})" for a in reversed(ARMS)], fontsize=8.5)
    ax.set_xlabel("Model metric, user-adjusted mean (EMM) with 95% CI; higher is better", fontsize=8.5)
    ax.tick_params(axis="x", labelsize=8)
    ax.grid(axis="x", color="#E8EAED")
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.set_axisbelow(True)
    fig.tight_layout()
    for ext in ("pdf", "png"):
        fig.savefig(FIG / f"trial_emm.{ext}", dpi=220)


if __name__ == "__main__":
    main()
