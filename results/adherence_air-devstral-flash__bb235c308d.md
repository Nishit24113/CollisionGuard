# Mechanism analysis: air-devstral-flash__bb235c308d

276 valid eligible trials. File-level partition adherence is a lower bound on violations (see script docstring).

## 1. Does the note reduce edit overlap?

| Condition | Trials | Both touch a shared file | Overlapping hunks | Raw conflict | Strict success |
|---|---|---|---|---|---|
| no_note | 138 | 60.9% (84/138) | 55.8% (77/138) | 46.4% (64/138) | 7.2% (10/138) |
| note | 138 | 60.9% (84/138) | 54.3% (75/138) | 37.7% (52/138) | 9.4% (13/138) |

## 2. Overlap -> conflict (both conditions pooled)

| Edit overlap | Trials | Raw conflict | Strict success |
|---|---|---|---|
| no shared file | 108 | 0.0% (0/108) | 0.0% (0/108) |
| shared file, no overlapping hunks | 16 | 0.0% (0/16) | 56.2% (9/16) |
| overlapping hunks | 152 | 76.3% (116/152) | 9.2% (14/152) |

## 3. Do agents obey the note's file partition? (note arm)

Notes that assign at least one file exclusively to one agent: 28.3% (39/138) of note trials.

| | Trials | Both adhere | A violated | B violated |
|---|---|---|---|---|
| trials with a file partition | 39 | 100.0% (39/39) | 0.0% (0/39) | 0.0% (0/39) |

| Adherence | Trials | Raw conflict | Clean merge | Strict success |
|---|---|---|---|---|
| both adhere | 39 | 41.0% (16/39) | 17.9% (7/39) | 5.1% (2/39) |
| at least one violation | 0 | - | - | - |

## 4. Per repository (note arm): adherence and success

| Repository | Note trials w/ partition | Both adhere | Success |
|---|---|---|---|
| dottxt_ai_outlines_task | 6 | 100.0% (6/6) | 0.0% (0/6) |
| dspy_task | 3 | 100.0% (3/3) | 0.0% (0/3) |
| go_chi_task | 6 | 100.0% (6/6) | 16.7% (1/6) |
| pallets_click_task | 3 | 100.0% (3/3) | 0.0% (0/3) |
| pallets_jinja_task | 6 | 100.0% (6/6) | 16.7% (1/6) |
| pillow_task | 12 | 100.0% (12/12) | 0.0% (0/12) |
| samuelcolvin_dirty_equals_task | 3 | 100.0% (3/3) | 0.0% (0/3) |
