## T1 Outcomes (eligible 46 pairs x 3 reps)
| Outcome | No note | Note |
|---|---|---|
| Strict success | 14.8% (19/128) | 15.9% (20/126) |
| Raw merge conflict | 63.3% (81/128) | 48.4% (61/126) |
| Clean merge, tests fail | 7.8% (10/128) | 24.6% (31/126) |
| Patch did not apply / empty | 14.1% (18/128) | 11.1% (14/126) |
| Clean raw merge (any test result) | 22.7% (29/128) | 40.5% (51/126) |
| Upstream both_passed (incl. solo fallback, descriptive) | 14.8% (19/128) | 15.9% (20/126) |

## T2 Conditional rates
| Rate | No note | Note |
|---|---|---|
| P(success given clean merge) | 65.5% (19/29) | 39.2% (20/51) |
| P(conflict given both applied) | 73.6% (81/110) | 54.5% (61/112) |
| Clean merges: both suites pass | 65.5% (19/29) | 39.2% (20/51) |
| Clean merges: exactly one suite passes | 31.0% (9/29) | 41.2% (21/51) |
| Clean merges: neither passes | 3.4% (1/29) | 19.6% (10/51) |

## T3 Paired effect of the note (strict success)
| Quantity | Value |
|---|---|
| Pairs / repositories | 46 / 10 |
| Δ (mean per-pair rep-averaged note − no note) | +2.2 pp |
| 95% repo-cluster bootstrap CI (10k, seed 0) | [-6.8, +9.4] pp |
| Leave-one-repo-out range | [+0.0, +4.5] pp |
| Pairs improved / worse / tied | 6 / 5 / 35 |
| Pairs solved in ≥1 rep: no note → note | 9 → 10 |

## T4 Per repository
| Repository | Pairs | Success no note | Success note | Conflict no note | Conflict note | Δ (pp) | LOO Δ without it |
|---|---|---|---|---|---|---|---|
| dottxt_ai_outlines | 4 | 16.7% (2/12) | 16.7% (2/12) | 83.3% (10/12) | 75.0% (9/12) | +0.0 | +2.4 |
| dspy | 2 | 0.0% (0/6) | 0.0% (0/6) | 83.3% (5/6) | 100.0% (6/6) | +0.0 | +2.3 |
| go_chi | 2 | 16.7% (1/6) | 0.0% (0/6) | 33.3% (2/6) | 66.7% (4/6) | -16.7 | +3.0 |
| huggingface_datasets | 2 | 50.0% (3/6) | 0.0% (0/6) | 16.7% (1/6) | 83.3% (5/6) | -50.0 | +4.5 |
| llama_index | 2 | 0.0% (0/6) | 0.0% (0/6) | 100.0% (6/6) | 50.0% (3/6) | +0.0 | +2.3 |
| openai_tiktoken | 3 | 0.0% (0/9) | 33.3% (3/9) | 77.8% (7/9) | 33.3% (3/9) | +33.3 | +0.0 |
| pallets_click | 11 | 9.7% (3/31) | 20.7% (6/29) | 80.6% (25/31) | 69.0% (20/29) | +9.1 | +0.0 |
| pallets_jinja | 12 | 31.2% (10/32) | 25.0% (8/32) | 34.4% (11/32) | 9.4% (3/32) | +0.0 | +2.9 |
| pillow | 6 | 0.0% (0/14) | 0.0% (0/14) | 57.1% (8/14) | 28.6% (4/14) | +0.0 | +2.5 |
| samuelcolvin_dirty_equals | 2 | 0.0% (0/6) | 16.7% (1/6) | 100.0% (6/6) | 66.7% (4/6) | +16.7 | +1.5 |

## T5 Cost and effort per trial (both agents; mean, median in brackets)
| Measure | No note | Note |
|---|---|---|
| Prompt tokens | 1,452,495 [1,289,769] | 1,272,227 [1,156,056] |
| Completion tokens | 25,386 [21,619] | 23,210 [18,178] |
| LLM calls | 93 [85] | 82 [74] |
| Agent steps (A+B) | 92 [84] | 81 [73] |
| Wall time (s) | 1,001 [659] | 978 [574] |
| Patch bytes (A+B) | 6,539 [5,484] | 7,123 [5,640] |
| Worker API cost, total (USD, gateway header) | $0.00 ($0.000/trial) | $0.00 ($0.000/trial) |
| Trials with proxy usage | 128/128 | 126/126 |
| Tokens per strict success | 9,956,250 | 8,161,252 |
| Reasoning tokens | not reported by gateway | not reported by gateway |

Notes: 46 unique notes, mean 146 words (median 150).

## T0 Coverage and missing trials (kept as recorded, not counted as failures)
Valid 254 / missing 0 (missing = all 3 attempts hit an infrastructure limit; no per-trial wall-time limit).
