# LLM judge vs our tastiness ratings

Judge: anthropic/claude-sonnet-5.5, temperature 0, request and recipe text only.

All: n 128, Spearman 0.06, Pearson 0.08, exact 32%, within 1 84%, MAE 0.88, bias (LLM - human) -0.27, weighted kappa 0.10

Replies calling the recipe bland or under-seasoned: advisor 59%, baselines 8%

## By source

- Baselines (unblinded): n 40, Spearman -0.24, Pearson -0.19, exact 38%, within 1 82%, MAE 0.93, bias (LLM - human) +0.35, weighted kappa -0.12
- Advisor, offline (unblinded): n 40, Spearman 0.19, Pearson 0.14, exact 18%, within 1 75%, MAE 1.07, bias (LLM - human) -0.78, weighted kappa 0.07
- Trial (blinded): n 48, Spearman 0.36, Pearson 0.34, exact 40%, within 1 94%, MAE 0.67, bias (LLM - human) -0.38, weighted kappa 0.26

## By user

- User 1: n 37, Spearman 0.24, Pearson 0.28, exact 51%, within 1 92%, MAE 0.61, bias (LLM - human) -0.07, weighted kappa 0.30
- User 2: n 27, Spearman -0.05, Pearson -0.11, exact 26%, within 1 81%, MAE 0.96, bias (LLM - human) -0.26, weighted kappa -0.07
- User 3: n 27, Spearman 0.13, Pearson 0.15, exact 33%, within 1 81%, MAE 0.93, bias (LLM - human) +0.26, weighted kappa 0.17
- User 4: n 37, Spearman 0.16, Pearson 0.14, exact 16%, within 1 81%, MAE 1.04, bias (LLM - human) -0.88, weighted kappa 0.07

## By method: mean rating

| Method | n | Human | LLM |
|---|---|---|---|
| Google Search | 20 | 3.23 | 3.60 |
| Zero-shot DeepSeek | 20 | 3.33 | 3.65 |
| Advisor, Inkling (offline) | 20 | 3.75 | 3.30 |
| Advisor, GPT-6-Luna (offline) | 20 | 3.95 | 2.85 |
| Trial, GPT-6-Luna arms | 20 | 3.60 | 2.90 |
| Trial, GPT-6.1-Terra arms | 23 | 2.87 | 2.61 |
| Trial, naive DeepSeek | 5 | 3.00 | 3.40 |

## Module 2 contrast on tastiness (user fixed effects, randomization p, 5000 permutations)

- human: Luna - Terra +0.64 (p 0.013), advisor - naive +0.40 (p 0.332)
- LLM:   Luna - Terra +0.30 (p 0.059), advisor - naive -0.69 (p 0.005)
