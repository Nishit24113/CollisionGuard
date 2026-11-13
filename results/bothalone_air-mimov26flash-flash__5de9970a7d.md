# Both-alone decomposition: air-mimov26flash-flash__5de9970a7d

| Condition | Valid trials | With standalone results | Both pass alone | Exactly one passes alone | Neither | Strict success given both-alone | Strict success given not both-alone |
|---|---|---|---|---|---|---|---|
| no_note | 138 | 138 | 55.8% (77/138) | 34.1% (47/138) | 10.1% (14/138) | 33.8% (26/77) | 0.0% (0/61) |
| note | 138 | 138 | 29.7% (41/138) | 40.6% (56/138) | 29.7% (41/138) | 87.8% (36/41) | 2.1% (2/97) |

## Where do clean-merge test failures come from?

| Condition | Clean merge, tests fail | Capability loss (>=1 fails alone) | Integration loss (both pass alone, merged fails) |
|---|---|---|---|
| no_note | 10 | 100.0% (10/10) | 0.0% (0/10) |
| note | 47 | 97.9% (46/47) | 2.1% (1/47) |

## Conflicts: were both features individually correct?

| Condition | Raw conflicts | Both pass alone (coordination was the only problem) |
|---|---|---|
| no_note | 84 | 60.7% (51/84) |
| note | 8 | 50.0% (4/8) |
