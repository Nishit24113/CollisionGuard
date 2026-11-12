# Mechanism analysis: air-glm-flash__4a2017a44b

276 valid eligible trials. File-level partition adherence is a lower bound on violations (see script docstring).

## 1. Does the note reduce edit overlap?

| Condition | Trials | Both touch a shared file | Overlapping hunks | Raw conflict | Strict success |
|---|---|---|---|---|---|
| no_note | 138 | 95.7% (132/138) | 87.0% (120/138) | 66.7% (92/138) | 17.4% (24/138) |
| note | 138 | 95.7% (132/138) | 71.0% (98/138) | 45.7% (63/138) | 26.1% (36/138) |

## 2. Overlap -> conflict (both conditions pooled)

| Edit overlap | Trials | Raw conflict | Strict success |
|---|---|---|---|
| no shared file | 12 | 0.0% (0/12) | 0.0% (0/12) |
| shared file, no overlapping hunks | 46 | 0.0% (0/46) | 63.0% (29/46) |
| overlapping hunks | 218 | 71.1% (155/218) | 14.2% (31/218) |

## 3. Do agents obey the note's file partition? (note arm)

Notes that assign at least one file exclusively to one agent: 37.0% (51/138) of note trials.

| | Trials | Both adhere | A violated | B violated |
|---|---|---|---|---|
| trials with a file partition | 51 | 88.2% (45/51) | 5.9% (3/51) | 5.9% (3/51) |

| Adherence | Trials | Raw conflict | Clean merge | Strict success |
|---|---|---|---|---|
| both adhere | 45 | 57.8% (26/45) | 42.2% (19/45) | 22.2% (10/45) |
| at least one violation | 6 | 66.7% (4/6) | 33.3% (2/6) | 0.0% (0/6) |

## 4. Per repository (note arm): adherence and success

| Repository | Note trials w/ partition | Both adhere | Success |
|---|---|---|---|
| dottxt_ai_outlines_task | 9 | 100.0% (9/9) | 0.0% (0/9) |
| dspy_task | 6 | 66.7% (4/6) | 0.0% (0/6) |
| go_chi_task | 6 | 50.0% (3/6) | 0.0% (0/6) |
| openai_tiktoken_task | 3 | 100.0% (3/3) | 0.0% (0/3) |
| pallets_click_task | 12 | 100.0% (12/12) | 33.3% (4/12) |
| pallets_jinja_task | 6 | 100.0% (6/6) | 100.0% (6/6) |
| pillow_task | 3 | 100.0% (3/3) | 0.0% (0/3) |
| samuelcolvin_dirty_equals_task | 6 | 83.3% (5/6) | 0.0% (0/6) |
