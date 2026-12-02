# Both-alone decomposition: air-qwen3635ba3b-flash__04becdb8c1

| Condition | Valid trials | With standalone results | Both pass alone | Exactly one passes alone | Neither | Strict success given both-alone | Strict success given not both-alone |
|---|---|---|---|---|---|---|---|
| no_note | 128 | 128 | 49.2% (63/128) | 35.9% (46/128) | 14.8% (19/128) | 30.2% (19/63) | 0.0% (0/65) |
| note | 126 | 126 | 31.0% (39/126) | 49.2% (62/126) | 19.8% (25/126) | 48.7% (19/39) | 1.1% (1/87) |

## Where do clean-merge test failures come from?

| Condition | Clean merge, tests fail | Capability loss (>=1 fails alone) | Integration loss (both pass alone, merged fails) |
|---|---|---|---|
| no_note | 10 | 100.0% (10/10) | 0.0% (0/10) |
| note | 31 | 100.0% (31/31) | 0.0% (0/31) |

## Conflicts: were both features individually correct?

| Condition | Raw conflicts | Both pass alone (coordination was the only problem) |
|---|---|---|
| no_note | 81 | 54.3% (44/81) |
| note | 61 | 32.8% (20/61) |

