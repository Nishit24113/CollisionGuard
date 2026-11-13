# Selector replay: deepseek

Cohort available: 44 pairs, 10 repositories. V(no note) = 19.7%, V(note all) = 44.7%.
Value = mean over pairs of the observed note-arm rate if selected else the no-note rate. Uplift vs expected random, 95% CI from 10k repository-cluster bootstrap draws (seed 0).

## Budget 10% (quota 4 of 44 pairs)

| Policy | Value (%) | Uplift vs random (pp) | 95% CI | Gap to oracle (pp) | Harmed pairs selected |
|---|---|---|---|---|---|
| random (expected) | 22.0 | 0.0 | — | — | — |
| similarity | 21.2 | -0.8 | [-2.8, +3.0] | -7.6 | 0 |
| risk | 23.5 | +1.5 | [-3.0, +4.1] | -5.3 | 0 |
| direct | 23.5 | +1.5 | [-2.8, +11.3] | -5.3 | 0 |
| matched | 23.5 | +1.5 | [-2.8, +11.3] | -5.3 | 0 |
| cpp | 27.3 | +5.3 | [+0.8, +10.2] | -1.5 | 0 |
| note_only | 22.0 | +0.0 | [-2.7, +6.1] | -6.8 | 0 |
| no_gate | 25.0 | +3.0 | [-1.4, +5.9] | -3.8 | 0 |
| k1 | 27.3 | +5.3 | [+0.8, +10.2] | -1.5 | 0 |
| struct | — | — | — | — | not scored for every pair |
| struct_symbol | — | — | — | — | not scored for every pair |
| struct_risk | — | — | — | — | not scored for every pair |
| oracle | 28.8 | +6.8 | [+1.0, +16.2] | +0.0 | 0 |

## Budget 25% (quota 11 of 44 pairs)

| Policy | Value (%) | Uplift vs random (pp) | 95% CI | Gap to oracle (pp) | Harmed pairs selected |
|---|---|---|---|---|---|
| random (expected) | 25.9 | 0.0 | — | — | — |
| similarity | 23.5 | -2.5 | [-7.8, +6.9] | -17.4 | 0 |
| risk | 31.1 | +5.1 | [-0.8, +9.9] | -9.8 | 0 |
| direct | 28.0 | +2.1 | [-4.9, +16.0] | -12.9 | 0 |
| matched | 28.0 | +2.1 | [-4.9, +16.0] | -12.9 | 0 |
| cpp | 31.8 | +5.9 | [+0.7, +11.1] | -9.1 | 0 |
| note_only | 25.0 | -0.9 | [-4.8, +6.5] | -15.9 | 0 |
| no_gate | 27.3 | +1.3 | [-3.1, +6.2] | -13.6 | 0 |
| k1 | 28.0 | +2.1 | [-2.4, +5.7] | -12.9 | 0 |
| struct | — | — | — | — | not scored for every pair |
| struct_symbol | — | — | — | — | not scored for every pair |
| struct_risk | — | — | — | — | not scored for every pair |
| oracle | 40.9 | +15.0 | [+9.5, +23.7] | +0.0 | 0 |

## Budget 50% (quota 22 of 44 pairs)

| Policy | Value (%) | Uplift vs random (pp) | 95% CI | Gap to oracle (pp) | Harmed pairs selected |
|---|---|---|---|---|---|
| random (expected) | 32.2 | 0.0 | — | — | — |
| similarity | 30.3 | -1.9 | [-11.6, +5.8] | -14.4 | 0 |
| risk | 36.4 | +4.2 | [-2.2, +7.3] | -8.3 | 0 |
| direct | 34.8 | +2.7 | [-3.9, +15.2] | -9.8 | 0 |
| matched | 34.8 | +2.7 | [-3.9, +15.2] | -9.8 | 0 |
| cpp | 37.1 | +4.9 | [-2.2, +10.3] | -7.6 | 0 |
| note_only | 34.1 | +1.9 | [-6.5, +11.3] | -10.6 | 0 |
| no_gate | 34.1 | +1.9 | [-4.6, +5.7] | -10.6 | 0 |
| k1 | 36.4 | +4.2 | [-2.5, +9.5] | -8.3 | 0 |
| struct | — | — | — | — | not scored for every pair |
| struct_symbol | — | — | — | — | not scored for every pair |
| struct_risk | — | — | — | — | not scored for every pair |
| oracle | 44.7 | +12.5 | [+8.1, +18.1] | +0.0 | 0 |

NOTE: cpp: 1 unscored pair(s) given neutral score 0: pallets_jinja_task/task1559/f4-f8
NOTE: risk: 1 unscored pair(s) given neutral score 0: pallets_jinja_task/task1559/f4-f8
NOTE: note_only: 1 unscored pair(s) given neutral score 0: pallets_jinja_task/task1559/f4-f8
NOTE: no_gate: 1 unscored pair(s) given neutral score 0: pallets_jinja_task/task1559/f4-f8
NOTE: k1: 1 unscored pair(s) given neutral score 0: pallets_jinja_task/task1559/f4-f8
NOTE: direct: 44 unscored pair(s) given neutral score 0: dottxt_ai_outlines_task/task1655/f6-f7, dottxt_ai_outlines_task/task1655/f7-f10, dottxt_ai_outlines_task/task1706/f4-f6, dottxt_ai_outlines_task/task1706/f5-f8, dspy_task/task8394/f3-f4, dspy_task/task8394/f3-f5, go_chi_task/task26/f1-f2, go_chi_task/task56/f1-f5, huggingface_datasets_task/task3997/f2-f4, huggingface_datasets_task/task6252/f4-f6, llama_index_task/task18813/f1-f5, llama_index_task/task18813/f2-f5, openai_tiktoken_task/task0/f2-f9, openai_tiktoken_task/task0/f3-f6, openai_tiktoken_task/task0/f6-f8, pallets_click_task/task2068/f2-f10, pallets_click_task/task2068/f5-f11, pallets_click_task/task2068/f5-f7, pallets_click_task/task2068/f6-f7, pallets_click_task/task2068/f7-f10, pallets_click_task/task2800/f1-f3, pallets_click_task/task2800/f1-f7, pallets_click_task/task2800/f2-f7, pallets_click_task/task2800/f6-f7, pallets_click_task/task2956/f1-f8, pallets_jinja_task/task1465/f2-f3, pallets_jinja_task/task1465/f2-f6, pallets_jinja_task/task1559/f1-f8, pallets_jinja_task/task1559/f4-f10, pallets_jinja_task/task1559/f4-f8, pallets_jinja_task/task1559/f6-f9, pallets_jinja_task/task1621/f1-f6, pallets_jinja_task/task1621/f2-f9, pallets_jinja_task/task1621/f3-f5, pallets_jinja_task/task1621/f4-f10, pallets_jinja_task/task1621/f4-f5, pallets_jinja_task/task1621/f6-f7, pillow_task/task25/f1-f5, pillow_task/task25/f2-f3, pillow_task/task290/f2-f3, pillow_task/task290/f4-f5, pillow_task/task68/f1-f5, samuelcolvin_dirty_equals_task/task43/f2-f3, samuelcolvin_dirty_equals_task/task43/f3-f7
NOTE: matched: 44 unscored pair(s) given neutral score 0: dottxt_ai_outlines_task/task1655/f6-f7, dottxt_ai_outlines_task/task1655/f7-f10, dottxt_ai_outlines_task/task1706/f4-f6, dottxt_ai_outlines_task/task1706/f5-f8, dspy_task/task8394/f3-f4, dspy_task/task8394/f3-f5, go_chi_task/task26/f1-f2, go_chi_task/task56/f1-f5, huggingface_datasets_task/task3997/f2-f4, huggingface_datasets_task/task6252/f4-f6, llama_index_task/task18813/f1-f5, llama_index_task/task18813/f2-f5, openai_tiktoken_task/task0/f2-f9, openai_tiktoken_task/task0/f3-f6, openai_tiktoken_task/task0/f6-f8, pallets_click_task/task2068/f2-f10, pallets_click_task/task2068/f5-f11, pallets_click_task/task2068/f5-f7, pallets_click_task/task2068/f6-f7, pallets_click_task/task2068/f7-f10, pallets_click_task/task2800/f1-f3, pallets_click_task/task2800/f1-f7, pallets_click_task/task2800/f2-f7, pallets_click_task/task2800/f6-f7, pallets_click_task/task2956/f1-f8, pallets_jinja_task/task1465/f2-f3, pallets_jinja_task/task1465/f2-f6, pallets_jinja_task/task1559/f1-f8, pallets_jinja_task/task1559/f4-f10, pallets_jinja_task/task1559/f4-f8, pallets_jinja_task/task1559/f6-f9, pallets_jinja_task/task1621/f1-f6, pallets_jinja_task/task1621/f2-f9, pallets_jinja_task/task1621/f3-f5, pallets_jinja_task/task1621/f4-f10, pallets_jinja_task/task1621/f4-f5, pallets_jinja_task/task1621/f6-f7, pillow_task/task25/f1-f5, pillow_task/task25/f2-f3, pillow_task/task290/f2-f3, pillow_task/task290/f4-f5, pillow_task/task68/f1-f5, samuelcolvin_dirty_equals_task/task43/f2-f3, samuelcolvin_dirty_equals_task/task43/f3-f7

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
| struct | 42/44 |
| struct_symbol | 42/44 |
| struct_risk | 42/44 |
| oracle | 44/44 |
