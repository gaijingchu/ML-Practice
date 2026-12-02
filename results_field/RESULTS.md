# Field-evaluation numbers

Anchors (best, worst) from the 40 baseline runs:

- shop_min: best 15, worst 75
- prep_min: best 17.5, worst 75
- price_usd: best 15, worst 66.5
- tastiness: best 5, worst 1
- nutrition: best -10, worst 5
- diet_violation: best 0, worst 1
- decide_min: best 0.816667, worst 5.33333

## Model selection (mean model metric over the user's five scenarios)

| Method | User 1 (all 7 metrics) | User 4 (4 metrics recorded for every run) |
|---|---|---|
| Google Search | 0.619 (n=5) | 0.695 (n=5) |
| Zero-shot DeepSeek | 0.613 (n=5) | 0.777 (n=5) |
| DeepSeek Harness + Inkling | 0.474 (n=5) | 0.818 (n=5) |
| DeepSeek Harness + GPT-6-Luna | 0.588 (n=5) | 0.814 (n=5) |
| Codex Harness + GPT-6-Luna | 0.632 (n=5) | 0.811 (n=5) |

Best on User 1: Codex Harness + GPT-6-Luna (its rank on User 4: 3)
Best on User 4: DeepSeek Harness + Inkling (its rank on User 1: 3)
Selection score (mean of the two users): Google Search 0.657, Zero-shot DeepSeek 0.695, DeepSeek Harness + Inkling 0.646, DeepSeek Harness + GPT-6-Luna 0.701, Codex Harness + GPT-6-Luna 0.722
Chosen: Codex Harness + GPT-6-Luna

## Inkling advisor minus baseline, model metric, 20 scenarios

- vs Google Search: mean +0.047, sd 0.191, advisor higher in 10/20
- vs Zero-shot DeepSeek: mean +0.012, sd 0.177, advisor higher in 9/20
- pooled (40 pairs): mean +0.029, sd 0.182

## Model metric per user (Inkling advisor and the two baselines, 7 metrics)

| User | Google | DeepSeek | Advisor | Advisor > Google | Advisor > DeepSeek |
|---|---|---|---|---|---|
| User 1 | 0.619 | 0.613 | 0.474 | 0/5 | 0/5 |
| User 2 | 0.555 | 0.660 | 0.540 | 2/5 | 0/5 |
| User 3 | 0.502 | 0.581 | 0.812 | 5/5 | 5/5 |
| User 4 | 0.721 | 0.681 | 0.758 | 3/5 | 4/5 |
- advisor - Google Search: mean +0.047, 95% bootstrap CI [-0.029, +0.132], sign test p 1.000
- advisor - Zero-shot DeepSeek: mean +0.012, 95% bootstrap CI [-0.061, +0.086], sign test p 0.824

## Power

- expected effect (Codex Harness + GPT-6-Luna vs both baselines, Users 1 and 4, 20 pairs): +0.045, its own sd 0.077, higher in 14/20
- sd used (Inkling vs both baselines, 40 pairs, all users): 0.182
- MDE with 20 participants: 0.114
- n for the expected effect: 128 -> 27 weeks at 5/week
- n with the chosen configuration's own sd: 23 -> 6 weeks
- n for half the effect: 510 -> 103 weeks

## Pilot

- User 2 cooked DeepSeek Harness + Inkling (Bengali Fish & Potato Curry (Macher Jhol style) with Lentils): shop_min est 35 / actual 60, prep_min est 100 / actual 90, price_usd est 56.82 / actual 30, tastiness est 5 / actual 4; model metric (offline) 0.49, task metric (field) 0.52
- User 3 cooked Zero-shot DeepSeek (Takeout-Style General Tso’s Chicken with Broccoli American C): shop_min est 35 / actual 17.55, prep_min est 40 / actual 34.1, price_usd est 63 / actual 11.02, tastiness est 3 / actual 4; model metric (offline) 0.51, task metric (field) 0.82
