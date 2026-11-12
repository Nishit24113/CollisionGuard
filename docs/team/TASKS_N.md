# Tasks for N (Nishit) — devstral2-123b cell + mechanism analyses

Read `README_TEAM.md` first. Your cell: `air-devstral-flash__c3b6333de0` on ASU Sol.

## Where your cell stands (from the copy you shared on 2026-11-10)
- 160/276 eligible trials attempted → **100 valid, 60 missing**, 116 not yet run.
- 48 of the missing are 3600 s time-outs (mostly no-note arm, click/jinja).
- 12 are **not your model's fault**: both go_chi pairs failed with
  `Failed to write patch1.patch` — the Sol fakeroot bug. J fixed it on `jash/sol-runs`
  (`--ignore-fakeroot-command` in `cg/apptainer_backend.py` + `scripts/docker2apptainer`).

## Step 1 — finish the panel (priority)
1. `git fetch; git checkout rhythm/baselines; git merge origin/jash/sol-runs` (brings the
   Sol fixes; no existing config hash changes).
2. Delete the 12 go_chi infra rows from your `trials_shard*.jsonl` so they rerun (keep a
   `.bak`), exactly as described in `docs/RUN_FLASH50.md` (2026-11-08 "data repair" entry).
3. Resubmit the same sbatch command (`scripts/run_sol_api.sbatch`, one key per shard via
   `CG_KEY_LABELS`). Finished trials are skipped. Target: all 276 attempted.
4. Do **not** change `trial_timeout_s` (3600) — it is part of your cell's hash. Report the
   missing rate next to your results instead.

## Step 2 — analyses (CPU only, no keys)
```bash
python -m cg.aggregate experiments/air-devstral-flash__c3b6333de0
python scripts/cell_tables.py experiments/air-devstral-flash__c3b6333de0 > results/devstral_flash_final_tables.md
python scripts/adherence.py experiments/air-devstral-flash__c3b6333de0      # edit-overlap mechanism
python -m cg.standalone experiments/air-devstral-flash__c3b6333de0 --dataset dataset   # each patch alone (Apptainer on Sol)
python scripts/bothalone.py experiments/air-devstral-flash__c3b6333de0
```
Questions these answer for devstral: does the note reduce overlapping hunks as much as for
GLM/DeepSeek? Is its weak/negative Δ a coordination-tax story (more "neither correct") or a
time-out story (its note arm times out more)?

## Step 3 — selector replay on devstral (needs one Air key)
On branch `research/cpp-v1` (see README §5), with `CG_API_KEY` set in your shell:
```bash
python scripts/export_cpp_inputs.py ../CollisionGuard/experiments/air-devstral-flash__c3b6333de0 devstral2-123b data/cpp/devstral_export
python -m cg.cpp audit   --trials data/cpp/devstral_export/trials.jsonl --worker-model devstral2-123b --baseline-protocol air-devstral-flash__c3b6333de0 --out artifacts/cpp_devstral_audit.json
python -m cg.cpp prepare --dataset-root ../CollisionGuard/dataset --subset-file ../CollisionGuard/dataset/subsets/flash.json --trials data/cpp/devstral_export/trials.jsonl --notes-dir data/cpp/devstral_export/notes --worker-model devstral2-123b --baseline-protocol air-devstral-flash__c3b6333de0 --source-revision flash50 --out data/cpp/devstral
python -m cg.cpp run --config config/cpp_v1_1.yaml --manifest data/cpp/devstral/pairs.jsonl --methods cpp direct matched --max-api-attempts 1100 --out artifacts/cpp_devstral_v1_1
python -m cg.cpp evaluate --manifest data/cpp/devstral/pairs.jsonl --trials data/cpp/devstral/trials.jsonl --scores artifacts/cpp_devstral_v1_1 --methods cpp direct matched --budgets 0.10 0.25 0.50 --cohort available --scope global --bootstrap 10000 --seed 0 --out artifacts/cpp_devstral_global
```
Use `config/cpp_v1_1.yaml` unchanged (frozen). If a pair stays unscored after one
resubmission, leave it unscored and say so.

## Deliverables
`results/devstral_*.md`, `results/adherence_air-devstral-*.md`, `results/bothalone_air-devstral-*.md`,
the evaluate CSV, a tarball of the experiment folder (without `cglogs/` if too large), and a
run-log entry in `docs/RUN_FLASH50.md` for every decision.
