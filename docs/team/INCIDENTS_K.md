# K's run log and incidents (laptop + ASU Sol, 2026-11-08/11)

Cell run by K: minimax-m3 workers on ASU Air, `air-minimax-flash__598f82ef2b`, 50 flash pairs x 2 conditions x 3 reps = 300 trials. Results: `results/minimax_flash_final_tables.md`, raw rows in `results/minimax_flash/`. **No config hash changed; no note edits.**

## Summary

| Cell | Hash | State (final, 2026-11-11) | Strict success (no note / note) |
|---|---|---|---|
| minimax-m3 | `598f82ef2b` | complete, 300/300 trials run; 254/276 eligible valid | 11.7% / 11.1%, Δ −0.4 pp [−7.7, +9.2] |

## Timeline

- **2026-11-08, laptop:** preflight passed for worker and planner. Too slow (~3.5 trials/h); 8 trials finished and were archived. The run resumed on Sol from the same experiment directory, so those rows count.
- **2026-11-08, Sol:** repo copied with `rsync`. The image gate passed for all 10 repos (go_chi after the fakeroot fix below).
- **2026-11-08 ~21:30 MST:** rep 0 submitted as array job 777148 (10 shards); reps 1–2 as job 777149 with an `afterok` dependency. All preflights OK.
- **2026-11-09 to 11:** shards 3 and 4 hit the 24 h limit and requeued themselves through the USR1 handler. Shard 6 did not requeue and was resubmitted; resume skipped finished rows. 0 duplicate trial keys in the final rows.
- **2026-11-11:** 300 rows in the experiment directory; final analysis run.

## Sol setup problems (fixed; no effect on results)

- **Account / partition:** run under the CSE598 class account on the Gaudi partition (`-p gaudi -q class_gaudi`) because general/public were busy. That partition rejects CPU-only jobs, so every job asks for `-G 1`; the run itself uses no accelerator (24 h limit).
- **Image build:** `mksquashfs` missing; fixed with `mamba install squashfs-tools` into the env.
- **go_chi images (Alpine) fail under `--fakeroot`:** same issue as in `INCIDENTS_J.md`; same fix (`--ignore-fakeroot-command` retry in `cg/apptainer_backend.py` and `scripts/docker2apptainer`). Jash already committed this, so no new code here.
- **One key per shard:** shard k used its own Air key, same idea as `CG_KEY_LABELS` in Jash's branch. Keys stayed in a chmod-600 file outside the repo.
- **`squeue`/`sacct` socket timeouts** on Sol at times; progress was checked by counting rows instead.

## Data notes

- Typst pairs ran but are excluded from the analysis (46 eligible pairs, 138 trials per condition).
- ASU Air sends no cost header, so cost is reported as tokens.
- One corrupt line in `notes_status.jsonl`; outcomes unaffected.
- Every patch failure has at least one agent at the 100-step limit; not yet audited.
