# Both-alone decomposition: air-deepseek-flash__cff5174129

| Condition | Valid trials | With standalone results | Both pass alone | Exactly one passes alone | Neither | Strict success given both-alone | Strict success given not both-alone |
|---|---|---|---|---|---|---|---|
| no_note | 131 | 131 | 64.1% (84/131) | 32.8% (43/131) | 3.1% (4/131) | 28.6% (24/84) | 0.0% (0/47) |
| note | 126 | 126 | 55.6% (70/126) | 35.7% (45/126) | 8.7% (11/126) | 80.0% (56/70) | 5.4% (3/56) |

## Where do clean-merge test failures come from?

| Condition | Clean merge, tests fail | Capability loss (>=1 fails alone) | Integration loss (both pass alone, merged fails) |
|---|---|---|---|
| no_note | 9 | 100.0% (9/9) | 0.0% (0/9) |
| note | 42 | 100.0% (42/42) | 0.0% (0/42) |

## Conflicts: were both features individually correct?

| Condition | Raw conflicts | Both pass alone (coordination was the only problem) |
|---|---|---|
| no_note | 98 | 61.2% (60/98) |
| note | 23 | 60.9% (14/23) |
