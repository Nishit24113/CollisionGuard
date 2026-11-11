# Counterfactual Plan Probing: implementation and run plan

Status: implementation ready for a mechanical pilot; **no new CPP performance
results have been measured**. The local branch is `research/cpp-v1`, based on
`225ac37`. The current connected repository could not be retrieved, so apply this
additive change to the current baseline checkout before running it. It does not
modify the coding runner, stored outcomes, or baseline configurations.

## 1. Question and method

**Can short, independent implementation sketches identify which feature pairs
benefit from the exact shared note already used in the coding experiment?**

For each pair, generate K=2 sketches per agent in each condition. An agent sees
only its own feature description; in the note condition it also sees the cached
shared note. These are inference calls without repository access, tools, tests,
patches, or recorded coding outcomes. The probe model matches the worker model.

A fixed GLM-5.3-Flash assessor receives both feature descriptions and all eight
crossed sketch comparisons in a single shuffled batch. Opaque comparison ids hide
the condition labels, worker identity, and sample indices. The note text itself
is not supplied to the assessor. Plan content may still reveal the intervention;
this is condition-label blinding, not a guarantee that the condition cannot be
inferred.

For each comparison, assess three properties: feature A's requirements are
preserved; feature B's requirements are preserved; and the proposed changes can
coexist. Each verdict is pass, fail, or unknown and requires textual evidence.
Define g=1 only when **all three pass**. Unknown contributes zero to this
conservative surrogate, is counted separately, and is never relabeled as a coding
failure. Let q0 and q1 average g over the four crossed comparisons in each arm.
The training-free selection score is **CPP = q1 - q0**. It is a surrogate for
benefit, not a calibrated success probability or an observed treatment effect.
The crossed comparisons share sketches and are not independent samples.

This tests a proposed method; novelty and usefulness remain to be established.
Plans can look compatible while subsequent code fails. The requirement gate
prevents superficial agreement obtained by omitting a requested feature from
automatically receiving full credit.

## 2. Freeze the experiment before inference

Use the exact flash manifest: 46 eligible pairs after excluding typst, with the
same original feature descriptions, note text, worker endpoint id, and baseline
protocol. Do not rewrite, shorten, or regenerate notes for outcome replay. A new
note is a new intervention and requires new coding trials.

`prepare` writes an outcome-free `pairs.jsonl`, a separate normalized
`trials.jsonl`, and `preparation.json`. Inference reads only the first file. Input,
note, configuration, prompt, implementation, and manifest hashes freeze identity.
Baseline protocol and dataset revision remain explicit provenance declarations;
the importer does not independently recover remote configuration hashes.

The code recognizes the committed TrialResult JSONL format and an explicit
normalized format. It does not guess the layout of unseen current exports.
Check the schema before adapting a different exporter. A normalized trial has:

```json
{"pair_id":"repo_task/task1/f1-f2","repo":"repo_task","worker_model":"glm-5-3-flash","baseline_protocol":"YOUR_EXACT_CELL_OR_CONFIG_HASH","condition":"note","rep":0,"evaluation_status":"valid","strict_success":true,"note_hash":"SHA256_OF_EXACT_NOTE"}
```

`strict_success` in such a compact export must come from the validated strict
evaluator. For raw rows, the importer requires patch-application evidence, a raw
merge procedure, and both test flags; upstream `success`/`both_passed` alone is
insufficient. An explicit strict label is rejected if it contradicts supplied
structural evidence. If valid note trials lack hashes, first recover the exact
notes from their original artifacts. `--trust-note-cache` is an explicit,
recorded provenance declaration, not an automatic workaround.

Use final trial records, not individual attempt rows. Resolve conflicting
duplicates upstream. Missing and pending trials have no observed success label;
they never become zero merely because the run stopped. Exhausting the coding
step limit is an observed failure when a terminal evaluation exists. Exhausting
all infrastructure attempts leaves a trial missing.

Expected preflight totals from the supplied final summaries:

| Worker | Valid no note / note | Missing no note / note | Strict successes | Analysis |
|---|---:|---:|---:|---|
| GLM-5.3-Flash | 138 / 138 | 0 / 0 | 24 / 36 | Primary complete panel, 46 pairs |
| DeepSeek-V4.1-Flash | 131 / 126 | 7 / 12 | 24 / 59 | Secondary available-case, 44 matched pairs |

The detailed DeepSeek missing-trial list and valid denominators imply **7 / 12**,
not the earlier narrative's 9 / 10. Verify against the trial ledger rather than
repairing labels to match a prose summary. The available checkout contains 300
older Qwen/Gaudi rows, including union merges; it is not these Air result cells.

Do not run gpt-oss-120b in this comparison: the frozen baseline measures harness
incompatibility and supplies no usable note-effect outcome variation. Keep Kimi
interim and MiniMax incomplete runs separate until their panel status is fixed;
retain negative effects when reporting completed compatible workers.

## 3. Inputs and installation

Required on the machine running the experiment:

- The current baseline checkout and actual trial-level GLM / DeepSeek exports.
- CooperBench's dataset directory containing `subsets/flash.json` and
  `<repo>/task<ID>/feature<ID>/feature.md`.
- The original notes, embedded in the trial rows or exported to the existing
  cache convention `<pair_id with / replaced by __>.txt`.
- Your existing Air credentials in `CG_API_KEY`, configured on that machine.
  Never put a key in a commit, command log, or chat message.

```bash
git switch -c research/cpp-v1
git apply --check /path/to/cpp_v1.patch
git apply /path/to/cpp_v1.patch
python3 -m venv .venv-cpp
source .venv-cpp/bin/activate
python -m pip install -r requirements-cpp.txt
python -m unittest discover -s tests -v
python -m cg.cpp doctor --config config/cpp_v1.yaml --check-endpoint
```

Skip branch creation and patch application if these changes are already in your
checkout. `doctor` checks exact endpoint ids without printing credentials. Air's
documented OpenAI-compatible endpoint is
`https://openai.rc.asu.edu/v1`; the implementation uses standard-library HTTP and
does not need vLLM, SGLang, a GPU allocation, or a new coding container. See the
[ASU API documentation](https://docs.rc.asu.edu/ai/api/). API cost headers, when
present, are recorded accounting values, not a claim that Air charged the team.

## 4. Audit and prepare GLM first

Set these paths to the real current files. A markdown results table is not a
substitute for a trial ledger. The example names intentionally do not assume
where the current cell exporter stores its shards.

```bash
export CG_DATASET_ROOT=/absolute/path/to/cooperbench/dataset
export CG_BASELINE_TRIALS=/absolute/path/to/glm-final-trials.jsonl
export CG_NOTES_DIR=/absolute/path/to/original-notes
export CG_BASELINE_PROTOCOL=EXACT_GLM_CELL_ID_AND_CONFIG_HASH
export CG_DATASET_REVISION=EXACT_DATASET_COMMIT_OR_MANIFEST_HASH

python -m cg.cpp audit \
  --trials "$CG_BASELINE_TRIALS" \
  --worker-model glm-5-3-flash \
  --baseline-protocol "$CG_BASELINE_PROTOCOL" \
  --out artifacts/cpp_glm_audit.json

python -m cg.cpp prepare \
  --dataset-root "$CG_DATASET_ROOT" \
  --subset-file "$CG_DATASET_ROOT/subsets/flash.json" \
  --trials "$CG_BASELINE_TRIALS" \
  --notes-dir "$CG_NOTES_DIR" \
  --worker-model glm-5-3-flash \
  --baseline-protocol "$CG_BASELINE_PROTOCOL" \
  --source-revision "$CG_DATASET_REVISION" \
  --out data/cpp/glm
```

Both commands accept multiple trial files after `--trials`. Inspect the audit:
GLM should reproduce 24/138 and 36/138 with no missing trials. Stop if the totals,
merge procedure, note identity, or eligible manifest differ. Export/adapt the
current schema explicitly instead of treating incompatible old data as current.

## 5. Mechanical pilot, then the frozen full run

Run the first four lexicographically sorted manifest pairs, chosen independently
of outcomes. The pilot checks endpoint ids, JSON completion, grounded requirement
quotes, anonymous ids, unknown rates, and request receipts. Its output is **not**
an estimate of method effectiveness.

```bash
python -m cg.cpp plan \
  --manifest data/cpp/glm/pairs.jsonl --limit 4 \
  --methods cpp --out artifacts/cpp_glm_v1

python -m cg.cpp run \
  --manifest data/cpp/glm/pairs.jsonl --limit 4 \
  --methods cpp --max-api-attempts 1100 --out artifacts/cpp_glm_v1
```

This needs 36 successful calls, before retries. The 1,100 ceiling is shared with
the subsequent full run in the same output directory. Inspect cached sketches
and assessments without reading the coding outcomes. Require all four scores,
complete receipt accounting, and valid ids. Review whether the evidence actually
supports its verdicts; a high unknown rate or universal scores is a diagnostic,
not permission to select an easier subset.

If the API requires a mechanical configuration fix, create a versioned config
and new output directory, record the reason, and restart the pilot. Freeze the
working version before outcome evaluation. Do not tune prompts to increase the
observed CPP-versus-baseline difference.

Successful-call counts without cache hits/retries, per 46-pair worker panel:

| Run | Worker calls / pair | GLM assessor calls / pair | Full-panel calls |
|---|---:|---:|---:|
| CPP, K=2 | 8 | 1 | 414 |
| Direct benefit forecast | 1 | 0 | 46 |
| Matched forecast ensemble | 8 | 1 | 414 |
| All three | 17 | 2 | 874 |

The matched forecast baseline repeats the direct forecast eight times and uses
one GLM aggregation call. It matches CPP's model-call mix and output ceilings;
it does not guarantee equal input tokens, reasoning effort, actual tokens, or
latency. Log those differences. Both GLM and DeepSeek panels need 1,748 successful
calls for all three methods, plus retries. This is not a dollar-cost estimate.

Submit the full GLM run on Sol using a **CPU** job:

```bash
mkdir -p logs
export CPP_MANIFEST="$PWD/data/cpp/glm/pairs.jsonl"
export CPP_OUT="$PWD/artifacts/cpp_glm_v1"
export CPP_VENV="$PWD/.venv-cpp"
export CPP_MAX_API_ATTEMPTS=1100
sbatch --account=YOUR_SOL_ACCOUNT --export=ALL scripts/run_cpp_sol.sbatch
```

All four array jobs must share the same manifest, config, output directory, and
ceiling. File locks prevent duplicate calls; the ledger bounds total HTTP
attempts across shards. Completed pilot calls are reused. Array jobs are
resumable: resubmit the same command after a scheduler interruption; inspect
`run-shard-*.json` and the logs. A failed score is left unscored, never replaced
with zero or silently excluded. Full evaluation requires all manifest scores.
The four-hour scheduler allocation is an initial operational setting, not a
guarantee that a slow gateway finishes; resume rather than changing the protocol.

Local alternative with the existing environment key:

```bash
python -m cg.cpp run \
  --manifest data/cpp/glm/pairs.jsonl --methods cpp direct matched \
  --out artifacts/cpp_glm_v1 --max-api-attempts 1100
```

Then repeat audit, preparation, and the same frozen run for
`deepseek-v4-1-flash` in `data/cpp/deepseek` and `artifacts/cpp_deepseek_v1`, using
its own exact baseline cell identity. The assessor remains GLM. Start with GLM
so the first comparison has all 46 pairs and all six observations per pair.

## 6. Baselines, ablations, and held-out evaluation

The **primary deployment-style comparison** ranks all 46 pairs globally using
training-free scores only. It answers where a fixed note quota is best spent.
The secondary repository-held-out comparison adds learned baselines under
outcome-blind per-repository quotas. Report both scopes explicitly; do not pool
their rows or choose the better-looking scope after seeing outcomes.

| Policy | Score / allocation | Purpose |
|---|---|---|
| No note; note all | Reference outcomes | Endpoint anchors, not equal-budget competitors |
| Random | Exact expected value under the same quotas | Necessary baseline without Monte Carlo noise |
| Similarity | Token-set Jaccard of feature descriptions | Cheap lexical overlap baseline |
| Probe risk | 1 - q0 | Risk versus predicted benefit using identical probes |
| Direct forecast | One worker call predicts signed note benefit | Simple LLM baseline |
| Matched forecast | Eight worker forecasts plus GLM aggregation | Control for the model-call mix |
| CPP | q1 - q0 | Proposed training-free selector |
| Note-only | q1 | Remove the no-note counterfactual |
| No requirement gate | Compatibility difference alone | Detect false agreement by dropping requirements |
| K=1 reuse | First sketch pair from the full batch | Sampling-quality diagnostic only |
| Observed-effect oracle | Rank empirical pair differences | In-sample ceiling, not deployable or a true-effect oracle |

Secondary learned baselines: no-note failure risk, a joint treatment-aware
classifier (S-learner), separate per-arm classifiers (T-learner), text-to-effect
ridge regression, and ridge calibration of CPP features. All use fixed
regularization and **leave one repository out**. Vocabulary and scalers are fit
only on training repositories. No hyperparameter or prompt search is performed
on the reported folds.

For learned selectors, ranking globally after cross-fitting can leak a test
repository's outcomes through other repositories' scores. The secondary
`--scope loro` protocol therefore fixes largest-remainder repository quotas
using only pair counts, then ranks within each held-out repository. Every policy,
including random and the oracle, gets those same quotas. At 10% some small
repositories receive zero notes; that is why the global training-free comparison
is also needed.

```bash
python -m cg.cpp evaluate \
  --manifest data/cpp/glm/pairs.jsonl --trials data/cpp/glm/trials.jsonl \
  --scores artifacts/cpp_glm_v1 --methods cpp direct matched \
  --budgets 0.10 0.25 0.50 --cohort complete --scope global \
  --bootstrap 10000 --seed 0 --out artifacts/cpp_glm_global

python -m cg.cpp evaluate \
  --manifest data/cpp/glm/pairs.jsonl --trials data/cpp/glm/trials.jsonl \
  --scores artifacts/cpp_glm_v1 --methods cpp direct matched \
  --budgets 0.10 0.25 0.50 --cohort complete --scope loro \
  --bootstrap 10000 --seed 0 --out artifacts/cpp_glm_loro
```

Use `--cohort available` for the separate DeepSeek analysis. It averages valid
repetitions within each pair and arm, and retains pairs having at least one valid
observation in both arms; this is not a complete-panel estimate. On the supplied
summary that is 44 pairs. Quotas are then floor(budget * 44), not floor(budget *
46). Probe every manifest pair before evaluation so missing probes cannot select
an easier analysis subset. Compare policies within each worker, not by pooling
raw rates across different model-dependent coverage.

## 7. Results to collect and interpretation

Outputs are `policy_results.json`, `policy_results.csv`, and
`selected_pairs.json`. Report, per model / scope / budget:

1. Strict policy value: the mean of each pair's observed note-arm success rate
   when selected and no-note rate otherwise. Weight pairs equally.
2. Uplift over no note and over expected random allocation, in percentage points.
3. Difference from the empirical observed-effect oracle at the same quota.
4. Number of empirically harmed pairs selected; treat this as a noisy diagnostic.
5. Eligible, evaluable, missing, and unreported coverage, with cohort definition.
6. Total selector request attempts, tokens, recorded cost coverage, and retries.

Use 10,000 whole-repository bootstrap draws with seed 0 for policy-minus-random
contrasts, retaining each pair's repeated outcomes together. These intervals are
conditional on frozen scores and quota assignments. They do **not** include
uncertainty from training, prompt selection, or unseen repositories; only ten
repositories are available. Do not interpret repeated plans as independent coding
trials or report a universal deployment guarantee from this panel.

Predeclare the 25% global allocation as the primary operating point; 10% and 50%
are secondary. Compare CPP against random and the direct / matched forecasts,
then use risk and ablations to explain any difference. If CPP does not improve on
them, report that result. The completed baseline note effects do not establish
that CPP selects beneficial pairs.

The budget is **note exposure**, not total inference spend. CPP evaluates notes
for all pairs, including those not selected, and requires both probe arms.
Account for all candidate notes, all selector calls, failed attempts, and selected
coding workers before claiming total savings against note-all. Current replay
exports do not supply complete worker/note ledgers; the implementation therefore
does not invent an end-to-end cost total. Unknown cost/usage stays NR/unknown,
not zero. Shared cached note-generation cost must not be counted repeatedly as
new spending across worker cells.

After this first frozen experiment, possible follow-ups are a blinded human audit
of verdicts, an independently run K=1 assessor (for actual compute comparisons),
and prospective selection on new task pairs. Those are separate experiments and
must not be claimed from the current replay.

## 8. Completion checklist

- [x] Isolated additive implementation and outcome-free scoring inputs.
- [x] Strict import, exact-note checks, resumable API cache, shared request cap.
- [x] Training-free and held-out baselines, ablations, CSV/JSON replay outputs.
- [x] Synthetic protocol and statistical checks; these are not model results.
- [ ] Retrieve the current GLM/DeepSeek ledgers, task texts, and note cache.
- [ ] Confirm Air access on the execution machine and pass the four-pair pilot.
- [ ] Finish the frozen GLM score panel and evaluate both scopes.
- [ ] Finish DeepSeek and report its available-case analysis separately.
- [ ] Add method-result tables/curves and limitations to the research report.
