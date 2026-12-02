# Module 2: blinded randomized trial

48 runs, 4 users x 12. Outcome: model metric on shop_min, prep_min, price_usd, tastiness, diet_violation, decide_min (no nutrition).
Randomization test with 20000 within-user permutations (seed 718).

## Runs per arm and user

| Arm | User 1 | User 2 | User 3 | User 4 | Total |
|---|---|---|---|---|---|
| Codex + GPT-6-Luna | 2 | 2 | 2 | 3 | 9 |
| DeepSeek Harness + GPT-6-Luna | 2 | 2 | 3 | 4 | 11 |
| Codex + GPT-6.1-Terra | 5 | 4 | 3 | 3 | 15 |
| DeepSeek Harness + GPT-6.1-Terra | 3 | 1 | 3 | 1 | 8 |
| Naive DeepSeek (request only) | 0 | 3 | 1 | 1 | 5 |

## Estimated marginal means (model metric, higher is better)

| Arm | n | Raw mean | EMM | SE |
|---|---|---|---|---|
| Codex + GPT-6-Luna | 9 | 0.796 | 0.784 | 0.022 |
| DeepSeek Harness + GPT-6-Luna | 11 | 0.819 | 0.794 | 0.020 |
| Codex + GPT-6.1-Terra | 15 | 0.735 | 0.754 | 0.017 |
| DeepSeek Harness + GPT-6.1-Terra | 8 | 0.731 | 0.742 | 0.024 |
| Naive DeepSeek (request only) | 5 | 0.723 | 0.723 | 0.031 |

Omnibus randomization p (spread of the five EMMs): 0.2284
Residual SD (within user, after arm): 0.067 on 40 df

## Contrasts

| Contrast | Estimate | SE | HC3 SE | 95% CI (classical) | Randomization p |
|---|---|---|---|---|---|
| Advisor (any) - naive | +0.045 | 0.033 | 0.053 | [-0.022, +0.112] | 0.2254 |
| GPT-6-Luna - GPT-6.1-Terra | +0.041 | 0.021 | 0.022 | [-0.002, +0.085] | 0.0580 |
| Codex - DeepSeek Harness | +0.001 | 0.021 | 0.021 | [-0.041, +0.044] | 0.9461 |
| Codex + Luna - DeepSeek H. + Luna | -0.010 | 0.030 | 0.030 | [-0.070, +0.051] | 0.7548 |
| GPT-6-Luna arms - naive | +0.066 | 0.035 | 0.053 | [-0.004, +0.136] | 0.0821 |

## Per metric: EMM in the metric's unit, and the Luna - Terra contrast

| Metric | Codex + GPT-6-Luna | DeepSeek Harness + GPT-6-Luna | Codex + GPT-6.1-Terra | DeepSeek Harness + GPT-6.1-Terra | Naive DeepSeek (request only) | Luna - Terra | p |
|---|---|---|---|---|---|---|---|
| tastiness | 3.52 | 3.59 | 2.97 | 2.87 | 2.84 | +0.64 | 0.013 |
| prep_min | 45.36 | 41.61 | 45.37 | 41.18 | 37.20 | +0.21 | 0.942 |
| shop_min | 24.04 | 24.91 | 24.31 | 23.43 | 27.73 | +0.61 | 0.789 |
| price_usd | 15.77 | 15.57 | 19.22 | 20.06 | 20.96 | -3.97 | 0.088 |
| decide_min | 1.20 | 1.54 | 1.13 | 2.13 | 2.38 | -0.26 | 0.175 |

## Robustness: EMMs and the two main contrasts under other choices

| Variant | Codex + GPT-6-Luna | DeepSeek Harness + GPT-6-Luna | Codex + GPT-6.1-Terra | DeepSeek Harness + GPT-6.1-Terra | Naive DeepSeek (request only) | Luna - Terra (p) | Advisor - naive (p) |
|---|---|---|---|---|---|---|---|
| z-score composite (slide) | +0.079 | +0.099 | -0.075 | -0.194 | -0.292 | +0.223 (0.034) | +0.269 (0.114) |
| without User 3 (app's own estimates, auto-picked) | 0.759 | 0.760 | 0.734 | 0.698 | 0.729 | +0.044 (0.056) | +0.009 (0.827) |
| tastiness only (blinded rating) | 3.524 | 3.594 | 2.972 | 2.873 | 2.838 | +0.636 (0.013) | +0.402 (0.342) |

## Power (two-arm comparison, 5% two-sided, 80% power, residual SD within user)

- Luna vs Terra difference 0.041: 41 runs per arm
- Codex vs DeepSeek Harness difference 0.001: 31315 runs per arm
- MDE with 24 runs per arm (our 48 runs split two ways): 0.054
