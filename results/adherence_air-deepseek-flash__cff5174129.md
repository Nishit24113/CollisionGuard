# Mechanism analysis: air-deepseek-flash__cff5174129

257 valid eligible trials. File-level partition adherence is a lower bound on violations (see script docstring).

## 1. Does the note reduce edit overlap?

| Condition | Trials | Both touch a shared file | Overlapping hunks | Raw conflict | Strict success |
|---|---|---|---|---|---|
| no_note | 131 | 100.0% (131/131) | 86.3% (113/131) | 74.8% (98/131) | 18.3% (24/131) |
| note | 126 | 96.0% (121/126) | 52.4% (66/126) | 18.3% (23/126) | 46.8% (59/126) |

## 2. Overlap -> conflict (both conditions pooled)

| Edit overlap | Trials | Raw conflict | Strict success |
|---|---|---|---|
| no shared file | 5 | 0.0% (0/5) | 0.0% (0/5) |
| shared file, no overlapping hunks | 73 | 0.0% (0/73) | 72.6% (53/73) |
| overlapping hunks | 179 | 67.6% (121/179) | 16.8% (30/179) |

## 3. Do agents obey the note's file partition? (note arm)

Notes that assign at least one file exclusively to one agent: 38.1% (48/126) of note trials.

| | Trials | Both adhere | A violated | B violated |
|---|---|---|---|---|
| trials with a file partition | 48 | 95.8% (46/48) | 2.1% (1/48) | 2.1% (1/48) |

| Adherence | Trials | Raw conflict | Clean merge | Strict success |
|---|---|---|---|---|
| both adhere | 46 | 26.1% (12/46) | 69.6% (32/46) | 43.5% (20/46) |
| at least one violation | 2 | 50.0% (1/2) | 50.0% (1/2) | 0.0% (0/2) |

## 4. Per repository (note arm): adherence and success

| Repository | Note trials w/ partition | Both adhere | Success |
|---|---|---|---|
| dottxt_ai_outlines_task | 9 | 100.0% (9/9) | 55.6% (5/9) |
| dspy_task | 5 | 80.0% (4/5) | 0.0% (0/5) |
| go_chi_task | 5 | 80.0% (4/5) | 60.0% (3/5) |
| openai_tiktoken_task | 3 | 100.0% (3/3) | 66.7% (2/3) |
| pallets_click_task | 11 | 100.0% (11/11) | 36.4% (4/11) |
| pallets_jinja_task | 6 | 100.0% (6/6) | 100.0% (6/6) |
| pillow_task | 3 | 100.0% (3/3) | 0.0% (0/3) |
| samuelcolvin_dirty_equals_task | 6 | 100.0% (6/6) | 0.0% (0/6) |
