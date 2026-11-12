# Selector replay: glm

Cohort available: 46 pairs, 10 repositories. V(no note) = 17.4%, V(note all) = 25.7%.
Value = mean over pairs of the observed note-arm rate if selected else the no-note rate. Uplift vs expected random, 95% CI from 10k repository-cluster bootstrap draws (seed 0).

## Budget 10% (quota 4 of 46 pairs)

| Policy | Value (%) | Uplift vs random (pp) | 95% CI | Gap to oracle (pp) | Harmed pairs selected |
|---|---|---|---|---|---|
| random (expected) | 18.1 | 0.0 | — | — | — |
| similarity | 17.4 | -0.7 | [-1.1, -0.2] | -7.2 | 0 |
| risk | 17.4 | -0.7 | [-1.1, -0.2] | -7.2 | 0 |
| direct | 17.4 | -0.7 | [-1.1, -0.2] | -7.2 | 0 |
| matched | 16.7 | -1.4 | [-3.0, -0.2] | -8.0 | 1 |
| cpp | 19.6 | +1.4 | [-0.7, +4.3] | -5.1 | 0 |
| note_only | 18.8 | +0.7 | [-1.0, +4.8] | -5.8 | 0 |
| no_gate | 17.4 | -0.7 | [-1.1, -0.2] | -7.2 | 0 |
| k1 | 19.6 | +1.4 | [-0.7, +4.3] | -5.1 | 0 |
| struct | 17.4 | -0.7 | [-1.1, -0.2] | -7.2 | 0 |
| struct_symbol | 17.4 | -0.7 | [-1.1, -0.2] | -7.2 | 0 |
| struct_risk | 17.4 | -0.7 | [-1.1, -0.2] | -7.2 | 1 |
| oracle | 24.6 | +6.5 | [+0.0, +10.2] | +0.0 | 0 |

## Budget 25% (quota 11 of 46 pairs)

| Policy | Value (%) | Uplift vs random (pp) | 95% CI | Gap to oracle (pp) | Harmed pairs selected |
|---|---|---|---|---|---|
| random (expected) | 19.4 | 0.0 | — | — | — |
| similarity | 18.8 | -0.5 | [-2.6, +3.8] | -11.2 | 0 |
| risk | 18.1 | -1.3 | [-4.7, +2.4] | -12.0 | 1 |
| direct | 15.9 | -3.4 | [-5.0, -0.7] | -14.1 | 2 |
| matched | 17.4 | -2.0 | [-5.5, +2.7] | -12.7 | 3 |
| cpp | 21.7 | +2.4 | [-0.5, +6.4] | -8.3 | 0 |
| note_only | 18.8 | -0.5 | [-2.6, +3.8] | -11.2 | 1 |
| no_gate | 19.6 | +0.2 | [-3.9, +4.8] | -10.5 | 1 |
| k1 | 21.7 | +2.4 | [-0.5, +6.4] | -8.3 | 0 |
| struct | 23.2 | +3.8 | [-1.6, +7.1] | -6.9 | 0 |
| struct_symbol | 17.8 | -1.6 | [-3.5, +2.0] | -12.3 | 1 |
| struct_risk | 17.4 | -2.0 | [-3.1, -0.5] | -12.7 | 1 |
| oracle | 30.1 | +10.7 | [+3.9, +14.1] | +0.0 | 0 |

## Budget 50% (quota 23 of 46 pairs)

| Policy | Value (%) | Uplift vs random (pp) | 95% CI | Gap to oracle (pp) | Harmed pairs selected |
|---|---|---|---|---|---|
| random (expected) | 21.6 | 0.0 | — | — | — |
| similarity | 23.2 | +1.6 | [-3.3, +6.8] | -6.9 | 2 |
| risk | 19.6 | -2.0 | [-5.2, +2.3] | -10.5 | 2 |
| direct | 16.7 | -4.9 | [-6.6, -1.5] | -13.4 | 4 |
| matched | 21.7 | +0.2 | [-2.2, +3.0] | -8.3 | 3 |
| cpp | 20.3 | -1.3 | [-2.7, +1.9] | -9.8 | 2 |
| note_only | 21.7 | +0.2 | [-2.2, +3.0] | -8.3 | 2 |
| no_gate | 19.6 | -2.0 | [-5.2, +2.3] | -10.5 | 2 |
| k1 | 20.3 | -1.3 | [-2.7, +1.9] | -9.8 | 2 |
| struct | 23.2 | +1.6 | [-3.3, +4.3] | -6.9 | 1 |
| struct_symbol | 17.0 | -4.5 | [-8.3, +0.2] | -13.0 | 4 |
| struct_risk | 19.2 | -2.4 | [-7.6, +2.2] | -10.9 | 2 |
| oracle | 30.1 | +8.5 | [+2.9, +11.5] | +0.0 | 0 |

## Score coverage (pairs with a score)

| Policy | Pairs |
|---|---|
| similarity | 46/46 |
| risk | 46/46 |
| direct | 46/46 |
| matched | 46/46 |
| cpp | 46/46 |
| note_only | 46/46 |
| no_gate | 46/46 |
| k1 | 46/46 |
| struct | 46/46 |
| struct_symbol | 46/46 |
| struct_risk | 46/46 |
| oracle | 46/46 |
