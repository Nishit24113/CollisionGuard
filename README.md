# CollisionGuard

CSE 572 (Fall 2026) group project. Code for running the CollisionGuard experiment on the [CooperBench](https://github.com/cooperbench/CooperBench) collaborative-coding benchmark.

## Proposed-method experiments

The additive `cg.cpp` runner implements **Counterfactual Plan Probing**: generate
short implementation sketches with and without the exact cached coordination
note, assess their requirement preservation and compatibility, and use the score
difference to select pairs under a note quota. It reuses validated coding outcomes
without changing the baseline runner. See [the implementation and run plan](docs/CPP_RUN_PLAN.md)
for input validation, a four-pair pilot, Sol submission, baselines, and result replay.
Install its lightweight dependencies with `pip install -r requirements-cpp.txt`;
API-only probing does not require the baseline serving stack.

## Problem
Two LLM coding agents can each complete their assigned task yet produce changes that **fail when combined** (e.g. both edit shared logic incompatibly). Predicting that a pair *will* conflict is not the same as knowing a short **coordination note** would *help*. CollisionGuard predicts, from the two task descriptions alone, **which task pairs benefit most from a coordination note before implementation**, and tests whether spending a fixed "note budget" on the highest-*benefit* pairs yields more successful integrations than spending it on the highest-*risk* pairs.

**Benefit (treatment effect):** `benefit(pair) = P(success | note) − P(success | no note)`, estimated with a per-condition (T-learner) model over text features of the two tasks.

## Data
[CooperBench](https://github.com/cooperbench/CooperBench) (Khatua et al., 2026; arXiv:2601.13295; MIT): 652 collaborative task pairs across 12 repositories / 4 languages, each with task descriptions, a base repository image, and hidden feature test suites. We use the `lite` (100-pair) and `flash` (50-pair) subsets. A "pair" = two features of one task; success = both agents' patches apply, merge cleanly under a raw (naive) `git merge`, **and** both hidden test suites pass on the merged tree (see `cg/parse_eval.py`; upstream `both_passed` is not used as the label).

## Method
- Two coding agents (one per feature, same model) run independently (CooperBench `coop` setting, **no inter-agent messaging**). Primary inference: ASU Air (e.g. `glm-5-3-flash`, `deepseek-v4-1-flash`); local reference: Qwen2.5-Coder-32B on Gaudi.
- **no-note** vs **note** condition: in the note condition a single shared coordination note (≤150 words, generated from the two task descriptions) is prepended to each agent's task.
- Each pair × condition × 3 reps. Outcome recorded per trial (success / merge status / per-feature tests / cost).
- Features: frozen MiniLM embeddings of the two task descriptions + similarity/overlap features → regularized per-condition classifiers → benefit estimate → benefit-vs-risk selection under a 25% note budget.

## Repository layout
```
cg/
  schema.py        TrialResult / PairSpec dataclasses + JSONL I/O
  pairs.py         enumerate CooperBench pairs (subsets / C(N,2))
  conditions.py    no-note vs note prompts; coordination-note generation
  notes.py         generate + cache one note per pair; note injection
  agents.py        OpenAI-compatible client (used to generate the note)
  parse_eval.py    CooperBench eval.json -> TrialResult
  apptainer_backend.py   Apptainer eval backend for HPC (no Docker daemon)
  cooper_run.py    wraps the CooperBench CLI + Apptainer backend + shim
  run_experiment.py  orchestrator: per pair x condition x rep, resumable
  aggregate.py     merge per-shard JSONLs -> dataset + summary stats
config/            default.yaml, images.txt, qwen_toolchoice.yaml
scripts/           Sol/SLURM job scripts + the docker->apptainer shim
INTEGRATION.md     how this wires into CooperBench (setting, eval.json path, model route)
RUN_ON_SOL.md      step-by-step run guide for an HPC cluster (SLURM + Apptainer)
```

## Running
Designed for ASU Sol: Slurm + Apptainer task containers, with inference on **ASU Air**
(no GPU needed). An optional Gaudi profile serves Qwen2.5-Coder-32B locally. Full steps
are in **[docs/SOL_RUNBOOK.md](docs/SOL_RUNBOOK.md)**. The plan and its implementation
status are in [docs/PLAN_baselines_first.md](docs/PLAN_baselines_first.md). In short:
```bash
bash scripts/sol_setup.sh                                         # env, pinned cooperbench + patch V2, dataset, tests
sbatch scripts/build_sif_job.sbatch config/images_pilot.txt      # task images
MODE=controls sbatch scripts/run_eval_cpu.sbatch                  # evaluator gate (no model) - must PASS
export OPENAI_API_KEY=...                                         # Air key, shell only
CG_CONFIG=config/air_glm_mswe.yaml CG_LIMIT=2 sbatch scripts/run_sol_api.sbatch
python -m cg.report experiments/air-glm-mswe__*/
```
Model-free tests: `python -m pytest -q tests`.

## Evaluation
Primary: held-out integration success at a fixed note budget (10/25/50%), benefit-based vs highest-risk vs random vs coordinate-all vs an observed-effect oracle. Also: Qini coefficient, Brier/ECE of the risk estimates, individual-task-completion guardrail, and token/time cost. Confidence intervals by bootstrap over repository families.

## License
MIT (see `LICENSE`). Built on CooperBench (MIT) — please cite the CooperBench paper if you use this.
