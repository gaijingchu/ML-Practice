# Module 2: the blinded, randomized trial

Input: `Baselines_final.xlsx` (repository root), sheet *Main*, rows 90-137: 48 plans made in the app's trial mode,
12 per user. For every request the app drew one of five arms at random and hid it until export:

| Arm | Harness | Model |
|---|---|---|
| `codex_luna` | Codex | GPT-6-Luna |
| `dsh_luna` | DeepSeek Harness | GPT-6-Luna |
| `codex_terra` | Codex | GPT-6.1-Terra |
| `dsh_terra` | DeepSeek Harness | GPT-6.1-Terra |
| `naive` | DeepSeek Harness | DeepSeek V4.1-Flash, given only the request |

```bash
python analyze_trial.py   # ../../results_trial/RESULTS.md, ../../final_report/generated/trial_*, ../../final_report/figures/trial_emm.*
```

| File | What it does |
|---|---|
| `load_trial.py` | Reads the 48 trial runs; reuses the cleaning, anchors and weights of `code/field` |
| `analyze_trial.py` | Outcome, fixed-effects model, EMMs, contrasts, randomization tests, per-metric effects, robustness checks, power, figure and LaTeX fragments |

**Outcome.** The model metric of `code/field` (fixed anchors from the 40 baseline runs, each user's own weights) on the
six metrics recorded for every trial run. Nutrition is left out because the trial recipes have no Ofcom score.

**Estimator.** Least squares of the outcome on arm and user (user fixed effects). Estimated marginal means (EMMs)
average the user effects with equal weight, so every arm is compared as if each user had tried it equally often.

**Inference.** A randomization test: arm labels are permuted within user 20,000 times (seed 718) and the model is
refit each time. Classical and HC3 standard errors are reported next to it.

**Robustness.** The z-score composite shown on our presentation slide, the analysis without User 3 (whose runs
showed one recipe and used the app's own estimates), and tastiness alone.
