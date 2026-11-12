# Tasks for K (Krish)

Read `README_TEAM.md`, then `METHOD_PACK.md`. Everyone runs the same 4-step pack on their
models; the split is one primary model + one extra each.

| | Model | Cell | Where it runs |
|---|---|---|---|
| Primary | **MiniMax-M3** | `air-minimax-flash__598f82ef2b` | your machine / keys |
| Extra | **control conditions on GLM-5.3-Flash** | new cell `air-glm-controls__<hash>` | your machine / keys |

## MiniMax — all 4 steps
First make the cell auditable: the report currently has MiniMax at 88/276 from a *summary*.
Share the experiment folder (identity.json, manifest.json, trials/attempts jsonl, proxy/) and
confirm from `identity.json` where it ran and its `trial_timeout_s` (the repo config inherits
3600; the report says "no ceiling" — one of those is wrong). Finish the panel to 276 attempted
if you can; otherwise report it as partial with missing/pending counts. Then steps 1–4
exactly as in METHOD_PACK with `MODEL=minimax-m3`.

## Controls — the experiment reviewers will ask for
Question: is it the *directives* in the note that help, or just *knowing what the other agent
is doing*? Two new conditions, same 46 pairs, worker GLM-5.3-Flash (cheapest complete model;
~$25 per full panel), 1 rep first (92 trials), 3 reps if interesting:

| Condition | Both agents receive | Purpose |
|---|---|---|
| `peer_info` | the other feature's description, nothing else | information-matched control |
| `generic` | a generic ~150-word coordination note with no task-specific content ("avoid editing the same functions; use unique names; append rather than reorder…") | length / priming control |

How: add the two conditions in `cg/conditions.py` (new `augmented_feature_md` variants), new
config `config/air_glm_controls.yaml` with `base: air_glm_flash.yaml`,
`experiment.id: air-glm-controls`, `conditions: [peer_info, generic]`, `reps: 1`. New id → new
hash; the existing GLM cell stays the no-note/note reference. Run with
`CELL=config/air_glm_controls.yaml bash scripts/run_flash50.sh` on your keys. **Write the
design (prompts, predeclared analysis) into `docs/RUN_FLASH50.md` before running.**
Analyse with `cell_tables.py` + `adherence.py`: if `peer_info` alone gets most of the
overlap/conflict reduction, the mechanism is awareness; if not, the directives matter.

## Deliverables
`results/minimax_summary.md` + the MiniMax pack files; `config/air_glm_controls.yaml`, the two
prompt templates, `results/glm_controls_tables.md`, `results/adherence_air-glm-controls*.md`,
and a one-paragraph interpretation; run-log entries.
