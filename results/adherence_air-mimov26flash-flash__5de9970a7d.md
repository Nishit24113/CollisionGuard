# Mechanism analysis: air-mimov26flash-flash__5de9970a7d

127 valid eligible trials. File-level partition adherence is a lower bound on violations (see script docstring).

## 1. Does the note reduce edit overlap?

| Condition | Trials | Both touch a shared file | Overlapping hunks | Raw conflict | Strict success |
|---|---|---|---|---|---|
| no_note | 69 | 87.0% (60/69) | 78.3% (54/69) | 68.1% (47/69) | 13.0% (9/69) |
| note | 58 | 65.5% (38/58) | 29.3% (17/58) | 6.9% (4/58) | 25.9% (15/58) |

## 2. Overlap -> conflict (both conditions pooled)

| Edit overlap | Trials | Raw conflict | Strict success |
|---|---|---|---|
| no shared file | 29 | 0.0% (0/29) | 0.0% (0/29) |
| shared file, no overlapping hunks | 27 | 0.0% (0/27) | 59.3% (16/27) |
| overlapping hunks | 71 | 71.8% (51/71) | 11.3% (8/71) |

## 3. Do agents obey the note's file partition? (note arm)

Notes that assign at least one file exclusively to one agent: 41.4% (24/58) of note trials.

| | Trials | Both adhere | A violated | B violated |
|---|---|---|---|---|
| trials with a file partition | 24 | 87.5% (21/24) | 8.3% (2/24) | 4.2% (1/24) |

| Adherence | Trials | Raw conflict | Clean merge | Strict success |
|---|---|---|---|---|
| both adhere | 21 | 4.8% (1/21) | 42.9% (9/21) | 23.8% (5/21) |
| at least one violation | 3 | 33.3% (1/3) | 66.7% (2/3) | 0.0% (0/3) |

## 4. Per repository (note arm): adherence and success

| Repository | Note trials w/ partition | Both adhere | Success |
|---|---|---|---|
| dottxt_ai_outlines_task | 7 | 100.0% (7/7) | 14.3% (1/7) |
| dspy_task | 4 | 50.0% (2/4) | 0.0% (0/4) |
| go_chi_task | 3 | 66.7% (2/3) | 33.3% (1/3) |
| openai_tiktoken_task | 2 | 100.0% (2/2) | 50.0% (1/2) |
| pallets_click_task | 4 | 100.0% (4/4) | 25.0% (1/4) |
| pallets_jinja_task | 1 | 100.0% (1/1) | 100.0% (1/1) |
| pillow_task | 1 | 100.0% (1/1) | 0.0% (0/1) |
| samuelcolvin_dirty_equals_task | 2 | 100.0% (2/2) | 0.0% (0/2) |
