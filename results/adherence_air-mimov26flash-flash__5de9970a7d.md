# Mechanism analysis: air-mimov26flash-flash__5de9970a7d

276 valid eligible trials. File-level partition adherence is a lower bound on violations (see script docstring).

## 1. Does the note reduce edit overlap?

| Condition | Trials | Both touch a shared file | Overlapping hunks | Raw conflict | Strict success |
|---|---|---|---|---|---|
| no_note | 138 | 87.0% (120/138) | 73.9% (102/138) | 60.9% (84/138) | 18.8% (26/138) |
| note | 138 | 63.8% (88/138) | 30.4% (42/138) | 5.8% (8/138) | 27.5% (38/138) |

## 2. Overlap -> conflict (both conditions pooled)

| Edit overlap | Trials | Raw conflict | Strict success |
|---|---|---|---|
| no shared file | 68 | 0.0% (0/68) | 2.9% (2/68) |
| shared file, no overlapping hunks | 64 | 0.0% (0/64) | 60.9% (39/64) |
| overlapping hunks | 144 | 63.9% (92/144) | 16.0% (23/144) |

## 3. Do agents obey the note's file partition? (note arm)

Notes that assign at least one file exclusively to one agent: 37.0% (51/138) of note trials.

| | Trials | Both adhere | A violated | B violated |
|---|---|---|---|---|
| trials with a file partition | 51 | 94.1% (48/51) | 3.9% (2/51) | 2.0% (1/51) |

| Adherence | Trials | Raw conflict | Clean merge | Strict success |
|---|---|---|---|---|
| both adhere | 48 | 4.2% (2/48) | 43.8% (21/48) | 27.1% (13/48) |
| at least one violation | 3 | 33.3% (1/3) | 66.7% (2/3) | 0.0% (0/3) |

## 4. Per repository (note arm): adherence and success

| Repository | Note trials w/ partition | Both adhere | Success |
|---|---|---|---|
| dottxt_ai_outlines_task | 9 | 100.0% (9/9) | 33.3% (3/9) |
| dspy_task | 6 | 66.7% (4/6) | 0.0% (0/6) |
| go_chi_task | 6 | 83.3% (5/6) | 16.7% (1/6) |
| openai_tiktoken_task | 3 | 100.0% (3/3) | 33.3% (1/3) |
| pallets_click_task | 12 | 100.0% (12/12) | 25.0% (3/12) |
| pallets_jinja_task | 6 | 100.0% (6/6) | 66.7% (4/6) |
| pillow_task | 3 | 100.0% (3/3) | 0.0% (0/3) |
| samuelcolvin_dirty_equals_task | 6 | 100.0% (6/6) | 16.7% (1/6) |
