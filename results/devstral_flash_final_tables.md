## T1 Outcomes (eligible 46 pairs x 3 reps)
| Outcome | No note | Note |
|---|---|---|
| Strict success | 7.2% (10/138) | 9.4% (13/138) |
| Raw merge conflict | 46.4% (64/138) | 37.7% (52/138) |
| Clean merge, tests fail | 8.0% (11/138) | 14.5% (20/138) |
| Patch did not apply / empty | 38.4% (53/138) | 38.4% (53/138) |
| Clean raw merge (any test result) | 15.2% (21/138) | 23.9% (33/138) |
| Upstream both_passed (incl. solo fallback, descriptive) | 12.3% (17/138) | 10.1% (14/138) |

## T2 Conditional rates
| Rate | No note | Note |
|---|---|---|
| P(success given clean merge) | 47.6% (10/21) | 39.4% (13/33) |
| P(conflict given both applied) | 75.3% (64/85) | 61.2% (52/85) |
| Clean merges: both suites pass | 47.6% (10/21) | 39.4% (13/33) |
| Clean merges: exactly one suite passes | 28.6% (6/21) | 36.4% (12/33) |
| Clean merges: neither passes | 23.8% (5/21) | 24.2% (8/33) |

## T3 Paired effect of the note (strict success)
| Quantity | Value |
|---|---|
| Pairs / repositories | 46 / 10 |
| Δ (mean per-pair rep-averaged note − no note) | +2.2 pp |
| 95% repo-cluster bootstrap CI (10k, seed 0) | [-3.9, +8.1] pp |
| Leave-one-repo-out range | [+0.0, +3.8] pp |
| Pairs improved / worse / tied | 6 / 3 / 37 |
| Pairs solved in ≥1 rep: no note → note | 9 → 11 |

## T4 Per repository
| Repository | Pairs | Success no note | Success note | Conflict no note | Conflict note | Δ (pp) | LOO Δ without it |
|---|---|---|---|---|---|---|---|
| dottxt_ai_outlines | 4 | 0.0% (0/12) | 0.0% (0/12) | 91.7% (11/12) | 66.7% (8/12) | +0.0 | +2.4 |
| dspy | 2 | 0.0% (0/6) | 0.0% (0/6) | 50.0% (3/6) | 66.7% (4/6) | +0.0 | +2.3 |
| go_chi | 2 | 16.7% (1/6) | 16.7% (1/6) | 33.3% (2/6) | 0.0% (0/6) | +0.0 | +2.3 |
| huggingface_datasets | 2 | 33.3% (2/6) | 0.0% (0/6) | 16.7% (1/6) | 33.3% (2/6) | -33.3 | +3.8 |
| llama_index | 2 | 0.0% (0/6) | 0.0% (0/6) | 100.0% (6/6) | 66.7% (4/6) | +0.0 | +2.3 |
| openai_tiktoken | 3 | 0.0% (0/9) | 33.3% (3/9) | 77.8% (7/9) | 55.6% (5/9) | +33.3 | +0.0 |
| pallets_click | 11 | 3.0% (1/33) | 6.1% (2/33) | 45.5% (15/33) | 42.4% (14/33) | +3.0 | +1.9 |
| pallets_jinja | 12 | 16.7% (6/36) | 19.4% (7/36) | 19.4% (7/36) | 16.7% (6/36) | +2.8 | +2.0 |
| pillow | 6 | 0.0% (0/18) | 0.0% (0/18) | 33.3% (6/18) | 22.2% (4/18) | +0.0 | +2.5 |
| samuelcolvin_dirty_equals | 2 | 0.0% (0/6) | 0.0% (0/6) | 100.0% (6/6) | 83.3% (5/6) | +0.0 | +2.3 |

## T5 Cost and effort per trial (both agents; mean, median in brackets)
| Measure | No note | Note |
|---|---|---|
| Prompt tokens | 2,247,655 [2,283,146] | 2,311,587 [2,381,156] |
| Completion tokens | 33,948 [31,062] | 29,591 [26,926] |
| LLM calls | 147 [148] | 148 [154] |
| Agent steps (A+B) | 145 [146] | 146 [152] |
| Wall time (s) | 5,544 [5,044] | 4,079 [3,972] |
| Patch bytes (A+B) | 7,214 [6,006] | 7,578 [5,718] |
| Worker API cost, total (USD, gateway header) | $0.00 ($0.000/trial) | $0.00 ($0.000/trial) |
| Trials with proxy usage | 138/138 | 138/138 |
| Tokens per strict success | 31,486,123 | 24,852,504 |
| Reasoning tokens | not reported by gateway | not reported by gateway |

Notes: 46 unique notes, mean 147 words (median 150).

## T0 Coverage and missing trials (kept as recorded, not counted as failures)
Valid 276 / missing 0 (missing = all 3 attempts hit an infrastructure limit; no per-trial wall-time limit).
