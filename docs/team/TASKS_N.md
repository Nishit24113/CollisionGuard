# Tasks for N (Nishit)

Read `README_TEAM.md`, then `METHOD_PACK.md`. Everyone runs the same 4-step pack on their
models; the split is one primary model + one extra each.

| | Model | Cell | Where it runs |
|---|---|---|---|
| Primary | **devstral2-123b** | `air-devstral-flash__c3b6333de0` | your Sol allocation |
| Extra | **qwen36-35b-a3b** | `air-qwen3635ba3b-flash__<hash>` (Rhythm's queue runs the trials; you run steps 2–4 on the exported folder) | Rhythm's Mac → tarball to you |

## devstral — all 4 steps
Before step 1: `git merge origin/jash/sol-runs` to get the Sol fixes, then delete the 12
go_chi `eval_error` rows from your `trials_shard*.jsonl` (keep a `.bak`) so they rerun — see
the 2026-11-08 "data repair" entry in `docs/RUN_FLASH50.md` for the exact procedure. Resubmit
the same sbatch. Keep `trial_timeout_s` 3600 (it is part of the hash); report the missing rate.
Your cell is interesting because the interim effect is *negative* (−4.4 pp on 15 pairs): if
that holds, devstral is a second "harmed" model next to Kimi — the mechanism numbers in step 2
(overlap reduction, "neither correct") decide whether it is a coordination-tax story or a
time-out story.

## qwen36 — steps 2–4
When Rhythm's queue finishes the cell he will push `results/qwen36_flash_final_tables.md` and
send you the experiment tarball. You run adherence/standalone/bothalone and the full
probe + replay pipeline for `MODEL=qwen36-35b-a3b`. Note: this cell has **no** per-trial time
limit (differs from yours) — say so next to its missing rate.

## Deliverables
Two `results/<slug>_summary.md` write-ups (devstral, qwen36) following METHOD_PACK §"write-up",
all result files listed in METHOD_PACK, run-log entries.
