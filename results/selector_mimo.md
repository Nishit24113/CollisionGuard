# Selector replay: mimo

Cohort available: 46 pairs, 10 repositories. V(no note) = 18.8%, V(note all) = 27.5%.
Value = mean over pairs of the observed note-arm rate if selected else the no-note rate. Uplift vs expected random, 95% CI from 10k repository-cluster bootstrap draws (seed 0).

## Budget 10% (quota 4 of 46 pairs)

| Policy | Value (%) | Uplift vs random (pp) | 95% CI | Gap to oracle (pp) | Harmed pairs selected |
|---|---|---|---|---|---|
| random (expected) | 19.6 | 0.0 | — | — | — |
| similarity | 20.3 | +0.7 | [-0.9, +3.9] | -5.8 | 0 |
| risk | 19.6 | -0.0 | [-1.2, +2.7] | -6.5 | 1 |
| direct | 21.0 | +1.4 | [-0.8, +6.0] | -5.1 | 0 |
| matched | 23.2 | +3.6 | [+0.0, +6.9] | -2.9 | 0 |
| cpp | 21.7 | +2.1 | [-0.8, +5.3] | -4.3 | 0 |
| note_only | 21.0 | +1.4 | [-1.2, +7.6] | -5.1 | 0 |
| no_gate | 19.6 | -0.0 | [-1.2, +2.7] | -6.5 | 1 |
| k1 | 21.7 | +2.1 | [-0.8, +5.3] | -4.3 | 0 |
| struct | 18.8 | -0.8 | [-3.1, +1.7] | -7.2 | 1 |
| struct_symbol | 21.0 | +1.4 | [-1.2, +4.6] | -5.1 | 0 |
| struct_risk | 17.4 | -2.2 | [-4.8, -0.9] | -8.7 | 2 |
| oracle | 26.1 | +6.5 | [+0.8, +10.1] | +0.0 | 0 |

## Budget 25% (quota 11 of 46 pairs)

| Policy | Value (%) | Uplift vs random (pp) | 95% CI | Gap to oracle (pp) | Harmed pairs selected |
|---|---|---|---|---|---|
| random (expected) | 20.9 | 0.0 | — | — | — |
| similarity | 21.0 | +0.1 | [-2.7, +5.5] | -10.9 | 1 |
| risk | 21.0 | +0.1 | [-3.8, +4.6] | -10.9 | 2 |
| direct | 21.0 | +0.1 | [-5.5, +3.7] | -10.9 | 2 |
| matched | 23.9 | +3.0 | [-2.5, +8.4] | -8.0 | 2 |
| cpp | 24.6 | +3.7 | [-0.2, +6.4] | -7.2 | 2 |
| note_only | 19.6 | -1.4 | [-8.6, +6.0] | -12.3 | 2 |
| no_gate | 23.2 | +2.3 | [-1.3, +5.0] | -8.7 | 2 |
| k1 | 20.3 | -0.6 | [-8.8, +4.6] | -11.6 | 3 |
| struct | 23.9 | +3.0 | [-0.9, +7.7] | -8.0 | 1 |
| struct_symbol | 21.0 | +0.1 | [-3.2, +3.6] | -10.9 | 0 |
| struct_risk | 19.6 | -1.4 | [-4.9, +4.7] | -12.3 | 2 |
| oracle | 31.9 | +11.0 | [+5.2, +15.3] | +0.0 | 0 |

## Budget 50% (quota 23 of 46 pairs)

| Policy | Value (%) | Uplift vs random (pp) | 95% CI | Gap to oracle (pp) | Harmed pairs selected |
|---|---|---|---|---|---|
| random (expected) | 23.2 | 0.0 | — | — | — |
| similarity | 26.1 | +2.9 | [-3.0, +8.2] | -6.5 | 2 |
| risk | 22.5 | -0.7 | [-6.7, +2.9] | -10.1 | 4 |
| direct | 25.4 | +2.2 | [-6.5, +6.7] | -7.2 | 3 |
| matched | 26.1 | +2.9 | [-4.0, +6.3] | -6.5 | 4 |
| cpp | 24.6 | +1.4 | [-4.3, +4.4] | -8.0 | 3 |
| note_only | 26.1 | +2.9 | [-4.5, +7.0] | -6.5 | 3 |
| no_gate | 23.9 | +0.7 | [-4.5, +4.9] | -8.7 | 4 |
| k1 | 22.5 | -0.7 | [-6.2, +3.9] | -10.1 | 3 |
| struct | 25.4 | +2.2 | [-2.8, +8.1] | -7.2 | 2 |
| struct_symbol | 21.0 | -2.2 | [-9.5, +4.0] | -11.6 | 4 |
| struct_risk | 24.6 | +1.4 | [-4.7, +6.4] | -8.0 | 2 |
| oracle | 32.6 | +9.4 | [+5.2, +14.1] | +0.0 | 0 |

NOTE: cpp: 1 unscored pair(s) given neutral score 0: pallets_jinja_task/task1559/f6-f9
NOTE: risk: 1 unscored pair(s) given neutral score 0: pallets_jinja_task/task1559/f6-f9
NOTE: direct: 1 unscored pair(s) given neutral score 0: pallets_jinja_task/task1559/f6-f9
NOTE: matched: 1 unscored pair(s) given neutral score 0: pallets_jinja_task/task1559/f6-f9
NOTE: note_only: 1 unscored pair(s) given neutral score 0: pallets_jinja_task/task1559/f6-f9
NOTE: no_gate: 1 unscored pair(s) given neutral score 0: pallets_jinja_task/task1559/f6-f9
NOTE: k1: 1 unscored pair(s) given neutral score 0: pallets_jinja_task/task1559/f6-f9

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
