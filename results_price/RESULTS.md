# Prices

## Validated dishes and the row each one is matched to

| User | Dish | Row | Row the sheet's ID points at | Human | Sheet price | Consistent |
|---|---|---|---|---|---|---|
| User 1 | Korean-style sheet-pan chicken and brown rice bowls | 90 | 90 | 25.39 | 7.4 | 8.70 |
| User 1 | Chicken marinara whole-wheat pasta | 91 | 91 | 16.91 | 10.62 | 11.75 |
| User 1 | Salsa chicken, black bean and brown rice bowls | 92 | 92 | 17.96 | 23.97 | 14.71 |
| User 1 | Lemon-mustard salmon with potatoes and peas | 93 | 93 | 24.04 | 17.16 | 17.85 |
| User 1 | Salsa chicken, black beans and brown rice | 94 | 94 | 20.04 | 11.8 | 11.61 |
| User 4 | Smoky TVP lentil chili | 75 | 75 | 7.59 | 9.66 | 7.68 |
| User 4 | Kimchi egg noodle stir-fry | 76 | 76 | 8.50 | 24.52 | 8.15 |
| User 4 | Soy-garlic tofu & bulgur | 77 | 77 | 8.54 | 24.41 | 7.79 |
| User 4 | Ginger-peanut tofu soba | 78 | 78 | 11.29 | 15.94 | 10.95 |
| User 4 | Lemon chicken gnocchi skillet | 79 | 79 | 16.95 | 22.44 | 15.19 |
| User 4 | Chicken fajita sweet potato bowls | 102 | 80 | 14.00 | 13.48 | 14.13 |
| User 4 | Kimchi tofu cabbage rice bowls | 81 | 81 | 9.79 | 7.61 | 9.78 |
| User 4 | Peanut-soy tofu rice-noodle bowls | 104 | 82 | 8.40 | 9.66 | 7.66 |
| User 4 | Lemon-garlic chickpea broccoli gnocchi | 105 | 83 | 13.06 | 24.52 | 12.93 |
| User 4 | Chicken peanut-lime noodles | 106 | 84 | 9.42 | 24.41 | 8.50 |

## Error against the human-verified price

| Estimate | n | MAE ($) | Median abs. error | Within 20% | r | Mean ratio |
|---|---|---|---|---|---|---|
| Sheet price | 9 | 8.18 | 37% | 22% | -0.32 | 1.13 |
| Consistent, same dishes | 9 | 4.63 | 18% | 56% | 0.43 | 0.78 |
| Consistent, all dishes | 15 | 3.00 | 9% | 73% | 0.62 | 0.85 |

## Results with the sheet prices and with the consistent prices

Price anchors (best, worst): sheet (15.0, 66.5), consistent (1.34, 28.85)

- Mean price, advisor / DeepSeek / Google: 27.36 / 39.34 / 34.52 | 13.63 / 8.93 / 10.17
- Offline model metric: Inkling advisor / DeepSeek / Google: 0.65 / 0.63 / 0.60 | 0.61 / 0.67 / 0.61
- Advisor beats Google / DeepSeek (of 20): 10 / 9 | 9 / 8
- Offline screen: chosen configuration (mean): Codex + GPT-6-Luna (0.72) | Codex + GPT-6-Luna (0.71)
- User 1: Codex + Luna / Inkling: 0.63 / 0.47 | 0.61 / 0.46
- Trial: GPT-6-Luna - GPT-6.1-Terra (p): +0.041 (0.057) | +0.040 (0.044)
- Trial: Codex - DeepSeek Harness (p): +0.001 (0.950) | -0.006 (0.762)
- Trial: advisor - naive (p): +0.045 (0.225) | +0.035 (0.285)
