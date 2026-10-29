# CollisionGuard

CSE 572 (Fall 2026) group project. Code for running the CollisionGuard experiment on the [CooperBench](https://github.com/cooperbench/CooperBench) collaborative-coding benchmark.

## Problem
Two LLM coding agents can each complete their assigned task yet produce changes that **fail when combined** (e.g. both edit shared logic incompatibly). Predicting that a pair *will* conflict is not the same as knowing a short **coordination note** would *help*. CollisionGuard predicts, from the two task descriptions alone, **which task pairs benefit most from a coordination note before implementation**, and tests whether spending a fixed "note budget" on the highest-*benefit* pairs yields more successful integrations than spending it on the highest-*risk* pairs.

**Benefit (treatment effect):** `benefit(pair) = P(success | note) − P(success | no note)`, estimated with a per-condition (T-learner) model over text features of the two tasks.

## Data
[CooperBench](https://github.com/cooperbench/CooperBench) (Khatua et al., 2026; arXiv:2601.13295; MIT): 652 collaborative task pairs across 12 repositories / 4 languages, each with task descriptions, a base repository image, and hidden feature test suites. We use the `lite` (100-pair) and `flash` (50-pair) subsets. A "pair" = two features of one task; success = both agents' patches merge (naive `git merge`) **and** both hidden test suites pass.

## Method
- Two `Qwen2.5-Coder-7B-Instruct` agents (one per feature) run independently (CooperBench `coop` setting, **no inter-agent messaging**), served by vLLM.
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
Designed for an HPC cluster (SLURM + Apptainer; no Docker daemon). Full steps in **[RUN_ON_SOL.md](RUN_ON_SOL.md)**. In short:
```bash
pip install cooperbench && pip install -r requirements.txt   # + vllm on a GPU node
cooperbench prepare                                          # download the benchmark
bash scripts/build_sif_job.sbatch config/images.txt         # build task images (.sif)
sbatch scripts/run_sol_a100.sbatch                          # serve model + run pairs (fill the TODO account/email first)
python -m cg.aggregate runs/                                # summarize results
```

## Evaluation
Primary: held-out integration success at a fixed note budget (10/25/50%), benefit-based vs highest-risk vs random vs coordinate-all vs an observed-effect oracle. Also: Qini coefficient, Brier/ECE of the risk estimates, individual-task-completion guardrail, and token/time cost. Confidence intervals by bootstrap over repository families.

## License
MIT (see `LICENSE`). Built on CooperBench (MIT) — please cite the CooperBench paper if you use this.
