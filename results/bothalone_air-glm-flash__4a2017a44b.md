# Both-alone decomposition: air-glm-flash__4a2017a44b

| Condition | Valid trials | With standalone results | Both pass alone | Exactly one passes alone | Neither | Strict success given both-alone | Strict success given not both-alone |
|---|---|---|---|---|---|---|---|
| no_note | 138 | 138 | 52.9% (73/138) | 41.3% (57/138) | 5.8% (8/138) | 32.9% (24/73) | 0.0% (0/65) |
| note | 138 | 138 | 49.3% (68/138) | 38.4% (53/138) | 12.3% (17/138) | 52.9% (36/68) | 0.0% (0/70) |

## Where do clean-merge test failures come from?

| Condition | Clean merge, tests fail | Capability loss (>=1 fails alone) | Integration loss (both pass alone, merged fails) |
|---|---|---|---|
| no_note | 18 | 100.0% (18/18) | 0.0% (0/18) |
| note | 39 | 100.0% (39/39) | 0.0% (0/39) |

## Conflicts: were both features individually correct?

| Condition | Raw conflicts | Both pass alone (coordination was the only problem) |
|---|---|---|
| no_note | 92 | 53.3% (49/92) |
| note | 63 | 50.8% (32/63) |
