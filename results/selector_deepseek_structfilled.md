# Selector replay: deepseek

Cohort available: 44 pairs, 10 repositories. V(no note) = 19.7%, V(note all) = 44.7%.
Value = mean over pairs of the observed note-arm rate if selected else the no-note rate. Uplift vs expected random, 95% CI from 10k repository-cluster bootstrap draws (seed 0).

## Budget 10% (quota 4 of 44 pairs)

| Policy | Value (%) | Uplift vs random (pp) | 95% CI | Gap to oracle (pp) | Harmed pairs selected |
|---|---|---|---|---|---|
| random (expected) | 22.0 | 0.0 | — | — | — |
| similarity | 21.2 | -0.8 | [-2.8, +3.0] | -7.6 | 0 |
| risk | 23.5 | +1.5 | [-2.3, +5.3] | -5.3 | 0 |
| direct | 23.5 | +1.5 | [-1.9, +6.6] | -5.3 | 0 |
| matched | 25.8 | +3.8 | [-2.3, +13.0] | -3.0 | 0 |
| cpp | 25.8 | +3.8 | [-1.4, +6.5] | -3.0 | 0 |
| note_only | 23.5 | +1.5 | [-2.8, +11.3] | -5.3 | 0 |
| no_gate | 25.0 | +3.0 | [-1.4, +5.9] | -3.8 | 0 |
| k1 | 25.8 | +3.8 | [-1.4, +6.5] | -3.0 | 0 |
| struct | 22.7 | +0.8 | [-3.0, +5.2] | -6.1 | 0 |
| struct_symbol | 22.0 | +0.0 | [-3.1, +3.7] | -6.8 | 0 |
| struct_risk | 22.7 | +0.8 | [-2.2, +7.0] | -6.1 | 0 |
| oracle | 28.8 | +6.8 | [+1.0, +16.2] | +0.0 | 0 |

## Budget 25% (quota 11 of 44 pairs)

| Policy | Value (%) | Uplift vs random (pp) | 95% CI | Gap to oracle (pp) | Harmed pairs selected |
|---|---|---|---|---|---|
| random (expected) | 25.9 | 0.0 | — | — | — |
| similarity | 23.5 | -2.5 | [-7.8, +6.9] | -17.4 | 0 |
| risk | 30.3 | +4.4 | [-1.0, +7.6] | -10.6 | 0 |
| direct | 25.8 | -0.2 | [-6.5, +4.9] | -15.2 | 0 |
| matched | 28.0 | +2.1 | [-4.2, +9.9] | -12.9 | 0 |
| cpp | 30.3 | +4.4 | [-0.5, +11.3] | -10.6 | 0 |
| note_only | 31.1 | +5.1 | [-2.9, +20.3] | -9.8 | 0 |
| no_gate | 31.1 | +5.1 | [-2.2, +11.7] | -9.8 | 0 |
| k1 | 31.1 | +5.1 | [-1.7, +14.5] | -9.8 | 0 |
| struct | 29.5 | +3.6 | [-2.5, +13.0] | -11.4 | 0 |
| struct_symbol | 29.5 | +3.6 | [-3.3, +11.3] | -11.4 | 0 |
| struct_risk | 28.0 | +2.1 | [-3.1, +12.7] | -12.9 | 0 |
| oracle | 40.9 | +15.0 | [+9.5, +23.7] | +0.0 | 0 |

## Budget 50% (quota 22 of 44 pairs)

| Policy | Value (%) | Uplift vs random (pp) | 95% CI | Gap to oracle (pp) | Harmed pairs selected |
|---|---|---|---|---|---|
| random (expected) | 32.2 | 0.0 | — | — | — |
| similarity | 30.3 | -1.9 | [-11.6, +5.8] | -14.4 | 0 |
| risk | 39.4 | +7.2 | [+1.1, +16.7] | -5.3 | 0 |
| direct | 31.8 | -0.4 | [-6.2, +4.9] | -12.9 | 0 |
| matched | 38.6 | +6.4 | [+0.0, +14.1] | -6.1 | 0 |
| cpp | 38.6 | +6.4 | [-0.5, +14.7] | -6.1 | 0 |
| note_only | 36.4 | +4.2 | [-4.2, +14.6] | -8.3 | 0 |
| no_gate | 37.1 | +4.9 | [-1.4, +13.3] | -7.6 | 0 |
| k1 | 36.4 | +4.2 | [-1.5, +13.0] | -8.3 | 0 |
| struct | 35.6 | +3.4 | [-3.4, +15.3] | -9.1 | 0 |
| struct_symbol | 35.6 | +3.4 | [-2.8, +11.8] | -9.1 | 0 |
| struct_risk | 34.8 | +2.7 | [-4.3, +10.9] | -9.8 | 0 |
| oracle | 44.7 | +12.5 | [+8.1, +18.1] | +0.0 | 0 |

NOTE: struct: 2 unscored pair(s) given neutral score 0: pallets_click_task/task2800/f1-f3, pallets_jinja_task/task1621/f2-f9
NOTE: struct_symbol: 2 unscored pair(s) given neutral score 0: pallets_click_task/task2800/f1-f3, pallets_jinja_task/task1621/f2-f9
NOTE: struct_risk: 2 unscored pair(s) given neutral score 0: pallets_click_task/task2800/f1-f3, pallets_jinja_task/task1621/f2-f9

## Score coverage (pairs with a score)

| Policy | Pairs |
|---|---|
| similarity | 44/44 |
| risk | 44/44 |
| direct | 44/44 |
| matched | 44/44 |
| cpp | 44/44 |
| note_only | 44/44 |
| no_gate | 44/44 |
| k1 | 44/44 |
| struct | 44/44 |
| struct_symbol | 44/44 |
| struct_risk | 44/44 |
| oracle | 44/44 |
