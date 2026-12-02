
# CollisionGuard: baselines-first implementation plan

Prepared 2026-11-07 from the repository at commit `225ac37` on `flash-v3-apptainer-fix`.
Working branch: `rhythm/baselines`.

> **Implementation status on this branch.** Priority 0 and most of Priority 1 are now
> implemented in code. Model-free unit tests pass locally. **None of it has run on Sol
> yet.** The evaluator gate (`scripts/run_eval_cpu.sbatch`, MODE=controls) has to pass
> on real task images before any model campaign. Priorities 2–4 are not implemented:
> they need non-degenerate outcome labels first. See [SOL_RUNBOOK.md](SOL_RUNBOOK.md)
> for the commands, and the status table at the end of this file.

## Decision (revised 2026-11-07: ASU Air + OpenCode)
Use **ASU Air** for primary inference. Use **OpenCode** as the proposed primary worker
harness, subject to a controlled development pilot. Keep CooperBench tasks, Apptainer
execution, and the corrected raw-merge evaluator. Keep the existing mini-SWE-agent path
for a matched harness comparison. Keep the local Qwen2.5-Coder-32B Gaudi deployment
as an optional later reference. Local HPU serving is off the primary critical path.

Order of work: validate the evaluator and obtain informative coding outcomes before
fitting allocation predictors. Then develop the candidate on development data and run a
frozen held-out comparison.

### Architecture
CollisionGuard is the experiment controller, Air is the model provider, OpenCode (or
mini-SWE-agent) is the worker harness, and CooperBench supplies tasks and evaluation.
These are independent choices, not competing benchmarks.

For each pair:
- Two isolated containers start from the identical base.
- One fresh worker session runs per feature.
- Each worker sees its own task, plus the fixed shared note in the note arm only.
- Both patches go through the same external raw-merge/test procedure.

The primary experiment has exactly two coding workers. There is no reviewer, no
subagents, and no inter-worker messaging. Reviewer-assisted teams are a separate, later
condition.

### Worker profile (primary)
- Air API key with an explicit model id; no Auto routing. Same model for both workers
  within a run.
- Edit and shell tools inside each isolated task container. Web fetch/search disabled,
  both in the harness and in the gateway add-ons (`x-obleth-boons: off`).
- No account-connected MCP, no ambient personal instructions, no human approvals during
  trials.
- Fresh state per worker: no session continuation and no peer git remote. Pin the
  compaction policy and account for any helper-model calls.
- Hidden tests and reference solutions stay evaluator-only. Isolation comes from
  container mounts, not harness directory permissions.

### Air/OpenCode preflight
1. Use `https://openai.rc.asu.edu/v1` with one documented key variable for all clients.
2. Snapshot authenticated `/v1/models` for the selected ids. Record resolved response
   model ids, and detect drift between batches.
3. Set an explicit reasoning effort. Disable add-ons with `x-obleth-boons: off`, and
   verify it reaches both worker and planner calls through a recording proxy.
4. Test a complete tool loop, not just a text reply.
5. Pin the OpenCode binary, config, provider adapter, and effective tools. Check the
   outbound requests rather than trusting accepted options.
6. Start with at most 4 active requests per model, with bounded retries and backoff.
   Distinguish queue time from task wall time. Use aggregate token/step limits plus a
   generous wall-time ceiling.

*Implemented on this branch:* items 1–4 and 6 for the mini-SWE-agent path
(`cg.preflight`, `cg.record_proxy`, `cg.proxy_audit`, `run_sol_api.sbatch`). Item 5 is
blocked on the OpenCode adapter; see [OPENCODE_ADAPTER.md](OPENCODE_ADAPTER.md).

## What was already implemented (at 225ac37)
- CooperBench pair enumeration, `coop --no-messaging` execution, and an Apptainer
  agent-container shim plus evaluation backend.
- A cached shared note generated from the two original task descriptions.
- A resumable pair/condition/repetition orchestrator and shard-level JSONL output.
- Gaudi, CUDA, and external-API Slurm launchers.
- A checked-in 300-row flash_v3 run: 50 pairs, two conditions, three repetitions.
  The rows identify `Qwen/Qwen2.5-Coder-32B-Instruct` and `vllm_gaudi`.
- Descriptive reporting of patch application and merge strategy.

That snapshot had no predictor training, allocation-policy evaluation, repository-split
implementation, or automated test suite. The embedding and scikit-learn dependencies
were listed, but the method itself was not present.

## Reproduced observations (flash_v3)
`python -m cg.report 'results/flash_v3/*.jsonl'`

| Observation | No note | Note |
|---|---|---|
| Scheduled trials | 150 | 150 |
| Rows with `error == null` | 136 | 111 |
| Both submitted patches applied | 22 | 42 |
| Both applied and merged with the naive strategy | 12 | 16 |
| Union fallback used | 10 | 26 |
| Both feature suites passed | 0 | 0 |

Additional checks:
- All 300 rows have zero recorded prompt/completion tokens. All individual-completion
  flags are false. All textual-conflict flags are false. The token and
  individual-completion fields are not collected by the old orchestrator; they are
  defaults, not observations.
- The thirty note-generation failures are ten pairs, each with all three note-arm
  repetitions blocked. Forty pairs have a recorded note, with one distinct note per
  pair. There are no duplicate `(pair_id, condition, rep)` keys.

The zero joint successes do not identify their cause. Model capability, prompting,
submission, container execution, and test evaluation are all still possible
explanations. The archive contains neither raw `eval.json` files nor agent
trajectories, so it cannot settle the diagnosis. Patch application is a useful
diagnostic. It does not establish individual task completion or integrated correctness.

**Added while implementing (from reading CooperBench 0.0.29 `eval/sandbox.py`):**
- When the naive merge conflicts, upstream re-tests agent1's patch *alone* against both
  suites and can report `both_passed=true` with `merge.strategy="solo-agent1"`. Upstream
  `both_passed` is therefore not an integration-success label.
- The `Argument list too long` failures come from upstream `_write_patch`. It inlines the
  base64-encoded patch into a `bash -c` argv string, which our backend then passed to
  `apptainer exec` as a single argument.
- The note template says "Agent A: … / Agent B: …", but the old `feature.md`
  augmentation never told each agent which one it was.

## Priority 0: validate the evaluation contract
Files: `cg/parse_eval.py`, `cg/apptainer_backend.py`, `scripts/patch_cooperbench.sh`,
`config/default.yaml`, `cg/schema.py`.
1. Pin CooperBench, the dataset, container identities, and the patch set. Fail on an
   unexpected upstream version or patch mismatch.
2. Make merge mode an actual runtime setting. Run the primary experiment with raw merge.
   Keep union as a separate named evaluation variant, and keep the raw conflict result
   even when union succeeds.
3. Define primary success as: both valid submitted patches, a clean raw merge, both
   hidden feature suites passing, and no evaluation error.
4. Add evaluator fixtures for: clean/correct integration, clean/incorrect integration,
   textual conflict, union-only resolution, invalid patch, missing patch, and evaluator
   failure. Test them without a model.
5. Validate task images with evaluator-only controls:
   - the untouched base;
   - each feature's reference implementation against its own tests;
   - the matching combined reference implementation against both suites.

   Do not require a naive merge of two standalone gold patches to work, because they may
   overlap by design. Keep reference solutions and hidden tests out of agent and planner
   visibility.
6. Save full evaluator stdout/stderr, exit codes, selected tests, patch sizes, and raw
   evaluation records. Transfer large payloads as files or stdin, not shell argv.

**Exit criterion:** the control fixtures behave correctly, and the real Apptainer task
controls agree with the pinned benchmark's expected results. No main model campaign
until this gate passes.

## Priority 1: fix experiment isolation and provenance
- Replace shared `feature.md` editing with per-trial immutable dataset views.
- Pre-generate notes before allocating coding trials:
  - bounded retries, nonempty validation, and atomic cache writes;
  - cache keys that include task-text hashes, note prompt version, planner model,
    generation config, and seed;
  - explicit A/B identity for each agent.
- Track blocked or retryable infrastructure attempts separately from coding outcomes.
  Preserve previous attempts.
- Unify credentials for the worker and planner clients.
- Pass seed, sampling settings, output limits, and step limits to the actual CooperBench
  coding agents.
- Include experiment/configuration identity in trial keys and artifact paths.
- Collect real usage. Represent unmeasured usage or standalone completion as unknown,
  not zero/false. Test each worker patch against its own feature suite.
- Scope process and Apptainer cleanup to the current trial or job.
- Fail clearly if readiness expires. Verify the expected model ID and a real multi-turn
  bash tool call.
- Make backups match the documentation, and verify archive completion. Do not promise
  automatic requeue.

**Exit criterion:** a simultaneous two-trial test shows no prompt contamination. Resume
separates configurations and preserves attempts. One command resumes an interrupted
development run without silently accepting infrastructure failures.

## Priority 2: Air models, harness comparison, and benchmark pilot
| Model id (exact gateway id) | Role | Initial reasoning |
|---|---|---|
| `glm-5-3-flash` | Primary worker candidate | explicit `low` (thinking cannot be disabled) |
| `deepseek-v4-1-flash` | Second worker candidate, both roles | explicit `low`; `none` is a separate ablation if supported |
| `devstral2-123b` | Optional coding comparator | confirm availability/tools; no reasoning control |
| `Qwen/Qwen2.5-Coder-32B-Instruct` | Optional local Gaudi reference | current non-reasoning profile; record TP and runtime |

A new worker model, reasoning level, or harness is a separate configuration with fresh
outcomes. Run GLM+GLM and DeepSeek+DeepSeek, never GLM only on feature A. Use one fixed
planner model and reasoning setting for notes, LLM risk, and LLM benefit, and keep it
separate from worker configuration. The planner needs an adequate output budget for an
always-thinking model. Validate nonempty content and finish status before enforcing
the 150-word cap.

| Cell | Harness | Model | Purpose |
|---|---|---|---|
| A | mini-SWE-agent | GLM Flash | Air transport/model check on the present worker path |
| B | OpenCode | GLM Flash | matched harness comparison |
| C | mini-SWE-agent | DeepSeek Flash | second matched cell |
| D | OpenCode | DeepSeek Flash | second-model confirmation |

Stage 1: 2 pairs × 2 models × 2 harnesses × 2 arms × 1 rep = 16 pair trials (32 worker
executions). Stage 2: 8 predeclared development pairs = 64 pair trials. Then freeze the
primary profile.

Sol provides CPU and task containers; Air provides inference. Do not label Air results
as self-hosted Gaudi measurements, or infer server HPU-hours from client wall time.

On development tasks, run three references: an independent pair, a planned pair, and a
single-agent/two-feature reference. Development notes must allow task-required
interface/import changes. Any changed note prompt is a new intervention version and
needs new outcomes.

**Exit criterion:** all of the following hold:
- trustworthy positive and negative outcomes;
- stable patch submission;
- known individual completion;
- enough outcome variation to make the allocation study informative.

## Priority 3: baselines before method development
Proposed modules: `cg/manifest.py` (implemented), `cg/features.py`, `cg/policies.py`,
`cg/train.py`, `cg/evaluate_policies.py`, and `tests/` (started).

Baselines:
- No coordination
- Coordinate all
- Random
- Text similarity
- Path-token overlap
- Learned risk
- LLM risk
- LLM benefit
- S-learner
- T-learner
- Observed-effect oracle

One paired-outcome campaign supports all policies. With 128 pairs, two arms, and three
repetitions, that is 768 pair trials, or 1,536 worker executions.

## Priority 4: candidate method and final comparison
Treat the embedding T-learner as a baseline. A candidate method can add structured
task-text features, regularized benefit estimation, and uncertainty adjustment.

Predeclared ablations:
- embeddings alone;
- embeddings plus dependency features;
- the same model with uncertainty-aware ranking.

Freeze the method before revealing outer-fold results. Report policy integration success
at 10/25/50% budgets, using repository-aware uncertainty analysis and paired
comparisons. The legacy two-proportion test treats repeated, paired observations as
independent and conditions on treatment-dependent completion. Its p-value does not
establish an integration-success effect.

## Suggested execution order
1. Pin and validate evaluator controls, preserve complete evidence.
2. Fix data isolation, retries, seeds where supported, usage, and identity.
3. Validate Air catalog/tool access, explicit reasoning, and disabled add-ons.
4. Run the small matched mini-SWE/OpenCode pilot with GLM and DeepSeek. Freeze one
   primary worker profile and a separate fixed planner/intervention.
5. Develop and compare allocation baselines on development/validation data.
6. Collect the main paired outcomes, and develop the candidate without test access.
7. Freeze all methods and evaluate held-out policies once.

## Implementation status (this branch)
| Plan item | Status | Where |
|---|---|---|
| P0.1 pin version + patch set | done: hard fail on version/patch mismatch | `cg/provenance.py`, `scripts/patch_cooperbench.sh` |
| P0.2 merge mode as runtime setting; raw default; keep naive result under union | done | `config/default.yaml` `merge.strategy`, `CG_MERGE_UNION`, patch V2 `naive_conflict` |
| P0.3 strict primary success | done (`success`); upstream value kept as `upstream_both_passed` | `cg/parse_eval.py` |
| P0.4 evaluator fixtures, model-free | done for the parser; 9 fixtures | `tests/test_parse_eval.py` |
| P0.5 image controls (base / gold-self / combined / merge-mechanics) | code done, **not yet run on Sol** | `cg/controls.py`, `run_eval_cpu.sbatch` |
| P0.6 full evaluator records; argv fix | done (stdin transfer for large scripts) | `cg/apptainer_backend.py` |
| P1 per-trial dataset views | done + concurrency test | `cg/dataset_view.py`, `tests/test_dataset_view.py` |
| P1 note pregen, retries, atomic cache, versioned keys, A/B identity | done | `cg/notes.py`, `cg/conditions.py` (prompt v3) |
| P1 attempts preserved, infra failures not accepted on resume | done | `cg/run_experiment.py`, `tests/test_resume.py` |
| P1 unified credentials | done (`CG_API_KEY` → `OPENAI_API_KEY` fallback) | `cg/agents.py` |
| P1 seed/temperature/step limit to coding agents | done via per-trial agent config | `cg/run_experiment.py` |
| P1 experiment identity in keys and paths | done | `cg/provenance.py` |
| P1 real usage; unknown ≠ 0 | done (from `result.json`) | `cg/parse_eval.py`, `cg/schema.py` |
| P1 standalone individual completion | code done, not yet run | `cg/standalone.py` |
| P1 scoped Apptainer cleanup + process-group kill | done | `docker2apptainer`, `cg/apptainer_backend.py`, launchers |
| P1 readiness: model ID + multi-turn tool call | done | `scripts/check_endpoint.py` |
| P1 backups to configured dest + verification; explicit requeue | done | `scripts/run_sol_gaudi.sbatch` |
| P2 Air launcher: worker/planner selection, reasoning effort, add-on header | done | `run_sol_api.sbatch`, `config/air_*.yaml` |
| P2 Air preflight (models snapshot, tool loop, response ids/headers) | done; failed closed (401) against the live endpoint without a key | `cg/preflight.py` |
| P2 outbound-request verification (effort/seed/headers actually sent) | done + test | `cg/record_proxy.py`, `cg/proxy_audit.py` |
| P2 planner output budget + finish-status validation | done (4096 tokens, `length` diagnosed) | `cg/notes.py`, `cg/agents.py` |
| P2 cells A + C (mini-SWE × GLM / DeepSeek) | runnable, **not yet run** | `docs/SOL_RUNBOOK.md` §7 |
| P2 cells B + D (OpenCode) | harness setting reserved; adapter **not implemented** | `docs/OPENCODE_ADAPTER.md` |
| P2 Gaudi provenance (container, vLLM version, HF revision, TP) | done, recorded per job | `scripts/run_sol_gaudi.sbatch` |
| P2 single-agent/two-feature reference | not started | — |
| P3/P4 policies, learners, evaluation | not started (needs labels) | — |
