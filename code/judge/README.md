# LLM judge against our tastiness ratings

Can an LLM rate how tasty a recipe is instead of us? `judge_tastiness.py` asks one judge model
(Claude Sonnet 5.5 through OpenRouter, temperature 0) to rate each of the 128 recipes we rated ourselves
(rows 3-42, 45-84 and 90-137 of `Baselines_final.xlsx`) on the sheet's 0-5 scale, from the user's request and
the recipe text only. `analyze_judge.py` compares its ratings with ours.

```bash
python judge_tastiness.py   # calls the API for rows not yet in ../../results_judge/llm_tastiness.csv (about $1 for all 128)
python analyze_judge.py     # ../../results_judge/RESULTS.md, ../../final_report/generated/judge_*, figure
```

The judge's ratings and its full replies are committed in `results_judge/llm_tastiness.csv`, so `analyze_judge.py`
runs without an API key. The key is read from `OPENROUTER_KEY` or `meal-prep-advisor/.env`.

Agreement measures: Spearman correlation, exact agreement (a half point in our rating matches either neighbour),
agreement within one point, quadratically weighted kappa (our half points rounded up), and mean bias.
The Module 2 contrasts are refit on the judge's ratings with the same model and randomization test as `code/trial`.
