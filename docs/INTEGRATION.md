# CollisionGuard × CooperBench — integration spec & runbook

**Decision (2026-10-25):** reuse CooperBench's own harness (runner + `eval/sandbox.py`) and run its per-task images via **Apptainer** on ASU Sol. We build only a thin layer around it. This file is the contract between our code and CooperBench, plus the exact things to **verify on a Linux box** (I wrote the code on Windows and could not `pip install cooperbench`).

## What CooperBench gives us (from the engineering brief)
- `pip install cooperbench` (Py 3.12+); `cooperbench prepare` downloads the dataset (also committed in-repo).
- Data unit = **task** (a feature pool). A **pair** = 2 features of the same task. 199 features → 652 pairs. Subsets: `lite` (100 pairs), `flash` (50).
- Per task: a **Docker image** (clones upstream repo @ a fixed commit, bakes a `runner.sh` with the task's **own** test command), and per feature: `feature.md` (shown to agent), `feature.patch` (gold), `tests.patch` (hidden tests).
- Agent deliverable = a **git patch**. Eval **strips test files** from the agent patch, then `runner.sh` applies patches and runs tests.
- `eval/sandbox.py` does the **naive `git merge`** of the two agents' patches + runs **both** hidden suites → writes `eval.json`. Default path has **no repair model** = our proposal's "raw merge" variant. ✅
- Model dispatch via **LiteLLM** → point it at our Qwen2.5-Coder endpoint (vLLM/SGLang).
- License **MIT**.

## Our two conditions → CooperBench
Both conditions run the two features **independently, no inter-agent messaging** (so NOT CooperBench's Redis `coop`/`team` mode). They differ only by whether a **shared coordination note** is prepended to what each agent reads.

- **no_note:** run each feature's agent on the stock `feature.md`.
- **note:** generate ONE shared note from the two `feature.md`s (≤150 words, before implementation, no tests/solutions), then run each agent on a **note-augmented `feature.md`** (note prepended). Eval is unchanged (it uses hidden `tests.patch`, not `feature.md`), so this is a clean, protocol-safe way to inject the note **without forking** CooperBench's agent.

We get two agent patches per pair → CooperBench eval merges + tests → `eval.json`.

## eval.json → our TrialResult (see `cg/parse_eval.py`)
| TrialResult | from eval.json |
|---|---|
| `success` | `both_passed` |
| `merged_clean` | `merge.status == "clean"` |
| `textual_conflict` | `merge.status == "conflicts"` |
| `tests_a_pass` / `tests_b_pass` | `feature1.passed` / `feature2.passed` |
| `individual_a_complete` / `b` | from a **separate `--setting solo` run** of each feature (its own tests pass alone) |
| tokens / wall_time | from the agent runner's `AgentResult` (LiteLLM usage) |

## ⚠️ MUST VERIFY on a Linux box with `cooperbench` installed (I could not)
1. **Exact `run`/`eval` CLI** and flags. Brief says: `cooperbench run -n NAME -r REPO -m MODEL [--setting coop|solo|team] [-f 1,2] [-a AGENT] [--subset lite] [--backend docker|modal|gcp]`, then `cooperbench eval -n NAME`. Confirm flag names + how a **pair** (two features) eval is produced from the runs. Confirm where `eval.json` lands.
2. **How to produce a two-agent pair merge** from independent (no-messaging) runs — i.e. which `--setting` yields `agent1.patch` + `agent2.patch` without enabling messaging. If `solo` only emits `solo.patch`, we may need to run each feature solo and **place the two patches as `agent{f}.patch`** in the eval log dir ourselves, then call eval. Confirm against `eval/sandbox.py` (`_setup_branches`, `test_merged`).
3. **Backend = apptainer:** there is **no apptainer backend** in CooperBench. Either (a) add a thin backend that `apptainer exec`s our converted `.sif` images, or (b) run eval where the image's `runner.sh` is invoked under Apptainer. See `scripts/build_apptainer.sh` and the backend stub note below.
4. **Note injection:** confirm the agent reads `feature.md` from the dataset dir at run time (so our note-augmented copy is picked up). If the agent instead receives the task text via an API arg, inject there instead.
5. The per-task **test command** really is inside each image's `runner.sh` (so don't hardcode pytest).

## Runbook — pilot TODAY (environment validation milestone)
On a Linux machine (lab box or a Sol interactive GPU session):
```bash
# 0. env
module load mamba/latest && mamba create -p /scratch/$USER/collisionguard/env python=3.12 -y
source activate /scratch/$USER/collisionguard/env
pip install cooperbench && pip install -r requirements.txt

# 1. get the benchmark + a tiny subset
cooperbench prepare
# pilot = the 16 pairs the proposal reserves; start from the `flash` subset to smoke-test

# 2. serve the coding model (separate GPU job on Sol: scripts/serve_model.sbatch)
export CG_API_BASE=http://<serve-node>:8000/v1  CG_MODEL=Qwen/Qwen2.5-Coder-7B-Instruct

# 3. convert this task's image to Apptainer (Sol has no Docker)
bash scripts/build_apptainer.sh dottxt_ai_outlines_task task1371

# 4. run ONE pair, both conditions, 1 rep — prove the loop end to end
python -m cg.run_experiment --subset flash --limit 1 --reps 1 \
    --conditions no_note note --out runs/pilot.jsonl --dry-run   # prints the cooperbench cmds first
# then drop --dry-run to actually run
```
Success for the milestone = one pair produces a `runs/pilot.jsonl` row with a real `success`/`merge`/tests result under both conditions.

## Apptainer backend stub (what to add)
CooperBench calls its backend to run `runner.sh` inside the task container. The thin shim: for image `akhatua/cooperbench-<repo>:task<id>`, pre-build `cooperbench-<repo>-task<id>.sif`, and have the backend run `apptainer exec --bind <logdir> <sif> /usr/local/bin/runner.sh <tests.patch> [feature.patch]`. Keep container `--writable-tmpfs` since `runner.sh` resets/apply-patches inside. (If adding a backend to the installed package is awkward, run eval via our own `apptainer exec` wrapper and feed patches in the layout `sandbox.py` expects.)
