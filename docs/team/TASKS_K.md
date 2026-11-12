# Tasks for K (Krish) — MiniMax panel + the control conditions

Read `README_TEAM.md` first. Your cell: `air-minimax-flash__598f82ef2b`.

## Step 1 — make the MiniMax cell auditable
The report currently has MiniMax at 88/276 (44 valid per arm, 4 missing, 184 pending) with
numbers taken from a summary, not from the trial ledger. Please:
1. Share the **experiment folder** (identity.json, manifest.json, trials_shard*.jsonl,
   attempts_shard*.jsonl, proxy/) — not a results table — so the paired estimate and CI can be
   recomputed from raw rows like the other models.
2. Confirm two facts the report states and I could not verify: where the cell ran (local
   Docker Mac or Sol) and its `trial_timeout_s` (the config in the repo inherits 3600; the
   report says "no wall-clock ceiling"). Both are in `identity.json`.
3. Finish the panel to 276 attempted if you can; otherwise we report it as partial with the
   missing/pending counts.
Then run `python -m cg.aggregate`, `scripts/cell_tables.py`, `scripts/adherence.py`,
`cg.standalone`, `scripts/bothalone.py` on it (see `TASKS_N.md` step 2 for the commands).

## Step 2 — the control conditions (the most valuable new experiment)
Reviewers will ask: *is it the coordination directives that help, or just knowing what the
other agent is doing?* We have no control yet. Design two new conditions as new cells on
**GLM-5.3-Flash** (the cheapest complete model, ~$25 for a full panel):

| Condition | What both agents receive | Purpose |
|---|---|---|
| `peer_info` | the *other feature's description* (no directives, no file assignments) | information-matched control |
| `generic` | a generic coordination note of the same length ("avoid editing the same functions, use unique names…") with no task-specific content | length/priming control |

Implementation sketch:
- Add the two conditions in `cg/conditions.py` (a new `augmented_feature_md` variant each).
- New config `config/air_glm_controls.yaml` with `base: air_glm_flash.yaml`,
  `experiment.id: air-glm-controls`, `conditions: [peer_info, generic]`, `reps: 1` first
  (46 × 2 = 92 trials); extend to 3 reps if the signal is interesting. New id → new hash; the
  existing GLM cell is untouched and remains the no-note / note reference.
- Run locally with `scripts/run_flash50.sh` on your own keys (`CELL=config/air_glm_controls.yaml`).
- Analyse with `scripts/cell_tables.py` + `scripts/adherence.py`: do the controls reduce
  overlapping hunks? If `peer_info` alone gives most of the conflict reduction, the story is
  "awareness", not "directives"; if not, the directives matter. Either answer is publishable.

Write the design (conditions, prompts, predeclared analysis) into `docs/RUN_FLASH50.md`
**before** running, so it is pre-registered like everything else.

## Deliverables
MiniMax experiment folder + `results/minimax_*.md`; `config/air_glm_controls.yaml`,
the two prompt templates, and the control-cell results with a one-paragraph interpretation.
