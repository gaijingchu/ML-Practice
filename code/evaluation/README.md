# Meal Prep Advisor against the baselines

Compares our agent (the Meal Prep Advisor) with the two baselines on the same 20 scenarios.
Input: `Baselines_10_29.xlsx` (repository root) and the Ofcom scores from `code/nutrition`.

```bash
python ../nutrition/compute_nutrition.py   # Ofcom score of all 60 recipes
python analyze.py                          # tables, figure and LaTeX fragments
```

| File | What it does |
|---|---|
| `load_runs.py` | Reads the 60 runs and the Preferences sheet, cleans the values (same rules as the baseline writeup) |
| `analyze.py` | Scorecard, per-scenario Pareto comparison, preference score; writes `results_ml/` and `report_ml/generated/` |
| `plot_scores.py` | Figure 1 of the writeup (preference score per user) |

**Preference score.** For each user, every metric is min-max scaled over that user's 15 runs
(1 = best value the user saw, 0 = worst) and averaged with the user's weights
(Very high 4, High 3, Medium 2, Low 1). `analyze.py` also reports the score with equal weights.
