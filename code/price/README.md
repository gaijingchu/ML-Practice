# Prices: human-verified checks and consistent estimates

Input: two sheets of `Baselines_final.xlsx` added at the end of the project.

| Sheet | What it holds |
|---|---|
| *LLM validation (price)* | 15 recipes (Users 1 and 4) whose cost a human worked out from online store prices, for the amount the recipe uses |
| *Main with consistent LLM price* | Every run re-priced by one LLM, no web search, one prompt (Aldi, else Giant Eagle, else elsewhere): cost of the amount used (column K), whole-package checkout (L), cost per portion (M) |

```bash
python analyze_price.py   # ../../results_price/RESULTS.md, ../../final_report/generated/price_*, ../../final_report/figures/price_validation.*
```

**Matching.** Each checked dish is matched to its run by its text: the full recipe text when the sheet has it, otherwise
the run of the same user whose title and summary contain every word of the short name (on a tie, the run the sheet's
Recipe ID points at). Four short names carry the ID of another recipe, so the name decides. The table of matches is at
the top of `results_price/RESULTS.md`.

**Validation.** Error of the sheet's price and of the consistent estimate against the human-verified price: mean absolute
error, median absolute percentage error, share within 20%, correlation, mean ratio. The sheet price is used only where
it is the run's own (rows 75-84 repeat other rows' prices).

**Robustness.** Every run's price is replaced by the consistent estimate, the price anchors are recomputed from the 40
baseline runs, and the offline comparison, the offline screen and the Module 2 contrasts are computed again
(5,000 within-user permutations).
