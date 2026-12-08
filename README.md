# Meal Prep Advisor

Team J2IS (Jeremy, Jingchu, Ignacy, Souraja), 10-718.

An agent that turns one free-text request ("healthy Chinese food, more vegetables") into meal-prep recipes,
a shopping list split by store, and cooking timers, plus everything we used to evaluate it against Google Search
and a zero-shot chatbot.

**Final report:** [`final_report/final_report.pdf`](final_report/final_report.pdf).
**Demo video (1:45):** [`final_report/meal_prep_advisor_demo.mp4`](final_report/meal_prep_advisor_demo.mp4)
(a full plan with GPT-6-Luna: settings, request, three recipes, shopping list, timers, ratings).
Earlier assignments: [baselines](report/baselines_writeup.pdf), [ML solution](report_ml/ml_writeup.pdf),
[field evaluation](report_field/field_writeup.pdf).

## Repository map

| Path | What it is |
|---|---|
| [`meal-prep-advisor/`](meal-prep-advisor/) | The app: Flask server, agent prompts, trial mode, tests. See its [README](meal-prep-advisor/README.md) |
| [`Baselines_final.xlsx`](Baselines_final.xlsx) | All data of the final report: every offline run, the 48 trial runs, each user's weights, the two pilot meals. User IDs are anonymous (User 1 to User 4) |
| [`code/nutrition/`](code/nutrition/) | Ofcom nutrient profiling score of every offline recipe, from USDA data |
| [`code/evaluation/`](code/evaluation/) | Offline scorecard of the first advisor against the baselines |
| [`code/field/`](code/field/) | Model metric with fixed anchors, offline comparison, model screen, power calculation, pilot |
| [`code/trial/`](code/trial/) | Module 2: the blinded, randomized trial (fixed effects, EMMs, randomization tests) |
| [`code/judge/`](code/judge/) | An LLM judge's tastiness ratings against ours |
| [`code/price/`](code/price/) | Human-verified prices against the LLM estimates, and every result recomputed with consistent prices |
| [`results_ml/`](results_ml/), [`results_field/`](results_field/), [`results_trial/`](results_trial/), [`results_judge/`](results_judge/), [`results_price/`](results_price/) | Every result in readable Markdown |
| [`final_report/`](final_report/) | The final report and the script that gathers its generated tables |
| [`Baselines.xlsx`](Baselines.xlsx), [`Baselines_10_29.xlsx`](Baselines_10_29.xlsx), [`data/`](data/), [`code/results/`](code/results/), [`results/`](results/), [`report/`](report/), [`report_ml/`](report_ml/), [`report_field/`](report_field/) | Data, code and writeups of the earlier assignments |

## Run the app

You need Docker and an [OpenRouter](https://openrouter.ai) API key. The GPT models use paid credit, about $0.10 per plan.

```bash
cd meal-prep-advisor
echo "OPENROUTER_KEY=sk-or-..." > .env
docker compose up --build        # then open http://localhost:8000
```

Fill in *Settings*, type what you are craving on the *Plan* screen and click *Suggest*.
Turn on *Trial mode* to get a randomly assigned, hidden model and harness, as in our trial.
`make test` runs the app's tests with the agent stubbed (no key needed).

## Reproduce every number in the final report

Python 3.10 or later.

```bash
pip install -r code/requirements.txt

cd code/nutrition && python test_npm_score.py && python compute_nutrition.py && cd ../..   # Ofcom scores -> code/nutrition/output/
cd code/evaluation && python analyze.py && cd ../..                                        # scorecard -> results_ml/, report_ml/generated/
cd code/field && python analyze_field.py && cd ../..                                       # model metric, comparison, screen, power, pilot -> results_field/, report_field/generated/
cd code/trial && python analyze_trial.py && cd ../..                                       # Module 2 -> results_trial/, final_report/generated/, final_report/figures/
cd code/judge && python analyze_judge.py && cd ../..                                       # LLM judge vs our ratings (cached; judge_tastiness.py re-asks, needs a key)
cd code/price && python analyze_price.py && cd ../..                                       # price checks and results with consistent prices -> results_price/
cd final_report && python collect.py && pdflatex final_report && pdflatex final_report
```

`analyze_trial.py` runs 20,000 permutations and takes a few minutes. All randomness is seeded.

## Data

`Baselines_final.xlsx`, sheet *Main*, one row per run:

| Rows | Runs |
|---|---|
| 3-42 | Google Search and zero-shot DeepSeek (V4.1-Flash, web chat), 4 users x 5 requests |
| 45-64 | Advisor, DeepSeek Harness + Inkling, the same 20 requests |
| 65-74 | User 1, DeepSeek Harness and Codex with GPT-6-Luna, the same 5 requests |
| 75-84 | User 4, the same two configurations (their shopping, cooking and price cells are not used, see the report) |
| 90-137 | The blinded trial, 12 runs per user, arm as exported by the app |

Columns: user, anonymous ID, request, method, the recipe chosen, time to decision, shopping time, cooking time, price,
tastiness (0-5), nutrition (Ofcom score), diet violation (0/1), portions. How raw cells become numbers (times typed as
minutes:seconds, ranges, whole-bag prices) is documented at the top of [`code/field/load_field.py`](code/field/load_field.py).
Sheet *Preferences* holds each user's weights (Very high 4, High 3, Medium 2, Low 1), *Nov19_IRL_Evals* the two
pilot meals, *Baselines* the protocol we followed for the baselines, *LLM validation (price)* 15 human-verified
prices, and *Main with consistent LLM price* every run re-priced by one LLM with one prompt (see [`code/price/`](code/price/)).

## Earlier assignments

The commands for the baselines writeup are in [`code/README.md`](code/README.md), for the ML solution in
[`code/evaluation/README.md`](code/evaluation/README.md), and for the field evaluation in
[`code/field/README.md`](code/field/README.md).
