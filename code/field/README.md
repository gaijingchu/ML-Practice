# Field evaluation: model selection, power and pilot

Input: `Baselines_final.xlsx` (repository root, sheets *Main*, *Preferences* and *Nov19_IRL_Evals*) and the Ofcom
scores from `code/nutrition` (80 recipes: rows 3-42 baselines, 45-84 the advisor configurations).
Rows 90-137, the blinded trial, are read by `code/trial`.

```bash
python ../nutrition/compute_nutrition.py   # Ofcom score of all 80 recipes
python analyze_field.py                    # results_field/RESULTS.md and report_field/generated/
```

| File | What it does |
|---|---|
| `load_field.py` | Reads the two baselines and the three advisor configurations, the users' weights and the two pilot meals |
| `analyze_field.py` | Model metric with fixed anchors, offline comparison with the baselines per user, model screen on Users 1 and 4, per-request table, power calculation, pilot table |

**Model metric.** Each metric is rescaled with fixed anchors, 1 = the best and 0 = the worst value among the 40 baseline
runs, and averaged with the user's weights (Very high 4, High 3, Medium 2, Low 1). The task metric is the same formula
on field measurements.

**Pilot.** The Recipe IDs in the sheet (12, 58) do not point at the dishes that were cooked; `PILOT_ROWS` in
`load_field.py` maps each cook to the recipe they confirmed (User 2: row 52, User 3: row 31).
