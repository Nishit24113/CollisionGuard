# Mechanism analysis: air-kimi-flash__b7a3ac7aec

276 valid eligible trials. File-level partition adherence is a lower bound on violations (see script docstring).

## 1. Does the note reduce edit overlap?

| Condition | Trials | Both touch a shared file | Overlapping hunks | Raw conflict | Strict success |
|---|---|---|---|---|---|
| no_note | 138 | 93.5% (129/138) | 73.2% (101/138) | 34.8% (48/138) | 41.3% (57/138) |
| note | 138 | 90.6% (125/138) | 60.1% (83/138) | 28.3% (39/138) | 28.3% (39/138) |

## 2. Overlap -> conflict (both conditions pooled)

| Edit overlap | Trials | Raw conflict | Strict success |
|---|---|---|---|
| no shared file | 22 | 0.0% (0/22) | 22.7% (5/22) |
| shared file, no overlapping hunks | 70 | 0.0% (0/70) | 60.0% (42/70) |
| overlapping hunks | 184 | 47.3% (87/184) | 26.6% (49/184) |

## 3. Do agents obey the note's file partition? (note arm)

Notes that assign at least one file exclusively to one agent: 37.0% (51/138) of note trials.

| | Trials | Both adhere | A violated | B violated |
|---|---|---|---|---|
| trials with a file partition | 51 | 88.2% (45/51) | 5.9% (3/51) | 5.9% (3/51) |

| Adherence | Trials | Raw conflict | Clean merge | Strict success |
|---|---|---|---|---|
| both adhere | 45 | 35.6% (16/45) | 62.2% (28/45) | 22.2% (10/45) |
| at least one violation | 6 | 16.7% (1/6) | 50.0% (3/6) | 16.7% (1/6) |

## 4. Per repository (note arm): adherence and success

| Repository | Note trials w/ partition | Both adhere | Success |
|---|---|---|---|
| dottxt_ai_outlines_task | 9 | 100.0% (9/9) | 22.2% (2/9) |
| dspy_task | 6 | 50.0% (3/6) | 16.7% (1/6) |
| go_chi_task | 6 | 50.0% (3/6) | 0.0% (0/6) |
| openai_tiktoken_task | 3 | 100.0% (3/3) | 33.3% (1/3) |
| pallets_click_task | 12 | 100.0% (12/12) | 0.0% (0/12) |
| pallets_jinja_task | 6 | 100.0% (6/6) | 100.0% (6/6) |
| pillow_task | 3 | 100.0% (3/3) | 0.0% (0/3) |
| samuelcolvin_dirty_equals_task | 6 | 100.0% (6/6) | 16.7% (1/6) |
