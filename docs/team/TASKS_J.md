# Tasks for J (Jash)

Read `README_TEAM.md`, then `METHOD_PACK.md`. Everyone runs the same 4-step pack on their
models; the split is one primary model + one extra each.

| | Model | Cell | Where it runs |
|---|---|---|---|
| Primary | **Kimi-K2.7-Code** (complete, 276/276) | `air-kimi-flash__b7a3ac7aec` | Sol (your folder) |
| Extra | **cross-model harm analysis** (all models) | — | analysis only, no runs |

## Kimi — steps 2–4 (step 1 is done: Δ −13.0 pp, CI [−25.3, −1.8])
Kimi is the paper's headline *negative* case: the strongest coder, and the only complete
model the note hurts. The hypothesis says that is because Kimi already localises its edits
(low baseline overlap) and the directives make one agent under-implement. Step 2 tests it:
- `adherence.py`: overlapping-hunk rate no note → note (prediction: already low, small drop).
- `bothalone.py`: both-correct-alone rate no note → note (prediction: drops), "neither
  correct" (rises), integration losses (expect 0, as for GLM/DeepSeek).
Step 3–4: run CPP + STRUCT on Kimi. The key question for the selector: **do CPP/STRUCT avoid
Kimi's 12 harmed pairs?** On GLM they selected 0 harmed pairs vs 2–3 for the forecast
baselines; Kimi is the real test. Also pull 2–3 trajectories where the note arm "passes one
suite only" and describe concretely what the under-implementing agent did (stopped at the
boundary? skipped a file it was told not to touch?). Those examples go in the paper.

## Extra — harm analysis across models (when GLM/DeepSeek/mimo/Kimi/devstral packs exist)
One table + one figure: for each model, the pairs the note harmed (note rate < no-note
rate), and for each selector the number of harmed pairs it selects at 10/25/50% budgets.
Inputs are all in `results/selector_*.md` and the `policy_results.csv` files; the per-pair
selections are in each `artifacts/cpp_<slug>_global/selected_pairs.json`. Deliver
`results/harm_analysis.md` with the script you used in `scripts/`.

## Also
Close out gpt-oss in one paragraph in `docs/team/INCIDENTS_J.md` (harness-compatibility table
only; the fixed-harness cell stays a separate, labelled configuration). Thanks for catching
the key exposure — our Mac cells were checked (0 files); keep the redaction step in the pack.

## Deliverables
`results/kimi_summary.md`, Kimi adherence/bothalone/selector files, `results/harm_analysis.md`,
run-log entries.
