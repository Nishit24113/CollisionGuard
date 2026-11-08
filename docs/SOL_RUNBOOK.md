# Running the baselines-first pipeline on ASU Sol

The primary route is **ASU Air for inference + Sol CPU nodes for task containers**.
It needs no GPU/HPU allocation and no model download. Gaudi is an optional reference
profile (§9).

Run every step in order. **Do not start a model campaign until step 4, the evaluator
gate, passes.**

---

## 0. One-time: fill in your Slurm account and email
Every `.sbatch` file has `TODO` placeholders. Find your account with `myaccounts`, then
fill all of them at once:
```bash
cd /scratch/$USER/collisionguard
ACCT=class_cse572fall2026      # <- your account from `myaccounts`
GAUDI_ACCT=$ACCT               # <- a Gaudi-enabled account, only for §9
sed -i "s/<your_slurm_account>/$ACCT/; s/<your_gaudi_account>/$GAUDI_ACCT/; s/<asurite>/$USER/" scripts/*.sbatch
grep -n "TODO" scripts/*.sbatch     # check the lines now hold real values
```

## 1. Get the code onto Sol
The repo must live at `/scratch/$USER/collisionguard`, because configs assume that path.
```bash
ssh $USER@sol.asu.edu                # off campus: Cisco VPN + Duo first
cd /scratch/$USER
git clone -b rhythm/baselines https://github.com/Nishit24113/CollisionGuard.git collisionguard
# or, from your laptop:
#   rsync -avP --exclude env --exclude dataset --exclude sif ./ <asurite>@sol.asu.edu:/scratch/<asurite>/collisionguard/
```
An existing checkout with an old `env/` is fine. The setup script reinstalls CooperBench
pristine, then re-patches it.

## 2. Setup (login node, about 10–20 min, idempotent)
```bash
cd /scratch/$USER/collisionguard && bash scripts/sol_setup.sh
```
This builds `./env`, installs pinned `cooperbench==0.0.29`, applies patch set V2, and
verifies the hashes against `config/pins.yaml`. It then downloads `./dataset` and runs
the model-free tests (`33 passed`). If the pin check fails, the script stops and prints
the fix.

## 3. Build task images (CPU job)
```bash
sbatch scripts/build_sif_job.sbatch config/images_pilot.txt   # 8 images for the Python pilot repos
# later, for the whole lite/flash set:
sbatch scripts/build_sif_job.sbatch config/images.txt         # 26 images
ls -la sif/                                                   # one .sif per task
```

## 4. Evaluator gate: Priority 0 (CPU, no model)
```bash
MODE=controls CG_REPOS="pallets_jinja_task pallets_click_task dottxt_ai_outlines_task" \
  sbatch scripts/run_eval_cpu.sbatch
# when it finishes:
cat experiments/controls_flash_*/summary.json
tail -n 5 logs/cgeval_cg-eval_*.out           # "GATE PASSED" or "GATE FAILED: N violation(s)"
```
What it checks on the real images: the base fails each hidden suite, each gold patch
passes its own suite, `combined.patch` (if shipped) passes both, merge mechanics
(empty / identical / invalid patch) behave as expected, and a >200 KiB patch passes
(the argv fix). Full evaluator output for every control is in `outputs/*.txt`.

**If the gate fails, stop here** and inspect `controls.jsonl`. A `gold_self` failure
means the image or test harness is broken. A `base` "passed" means that suite does not
discriminate. Neither is a model problem. Run the gate for the full subset before the
main campaign: `MODE=controls sbatch scripts/run_eval_cpu.sbatch`.

## 5. Air preflight (login node is fine: a few small requests)
Keep the key in your shell only. Never put it in a file.
```bash
source activate /scratch/$USER/collisionguard/env
export OPENAI_API_KEY='<your Air key>'
# what does the gateway really list? (exact ids, metadata)
python - <<'PY'
import json, os, urllib.request
r = urllib.request.Request("https://openai.rc.asu.edu/v1/models",
    headers={"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]})
print(json.dumps([m["id"] for m in json.load(urllib.request.urlopen(r))["data"]], indent=1))
PY
# the real tool loop, with each profile's own model id / effort / headers:
python -m cg.preflight --from-config config/air_glm_mswe.yaml      --role worker  --out experiments/preflight/glm.json
python -m cg.preflight --from-config config/air_deepseek_mswe.yaml --role worker  --out experiments/preflight/deepseek.json
python -m cg.preflight --from-config config/air_glm_mswe.yaml      --role planner --out experiments/preflight/planner.json
```
Each run must print `PASS models`, `PASS tool_call`, and `PASS multi_turn`. Then check
`response_models` and `response_headers` in the JSON:
- If an id is wrong, fix `model.name` in the profile. Use the exact gateway id.
- If the model answers in prose instead of calling the tool, rerun with
  `--tool-choice required`. If that passes, add `tool_choice: required` to
  `config/agent_air.yaml`. That creates a new config hash, which is intended.

## 6. Choose the pilot pairs (frozen once used)
```bash
python -m cg.manifest --subset flash --repos pallets_jinja_task pallets_click_task dottxt_ai_outlines_task
```
`CG_LIMIT=2` uses the first two pairs listed. To choose specific pairs, set
`experiment.pairs: [<pair_id>, ...]` in **both** Air profiles *before* the first run.
The first run freezes `manifest.json` per experiment.

## 7. Pilot stage 1: cells A and C, 2 pairs × 2 arms × 1 rep
```bash
export OPENAI_API_KEY='<your Air key>'          # sbatch passes your environment to the job
CG_CONFIG=config/air_glm_mswe.yaml      CG_LIMIT=2 sbatch scripts/run_sol_api.sbatch   # cell A
CG_CONFIG=config/air_deepseek_mswe.yaml CG_LIMIT=2 sbatch scripts/run_sol_api.sbatch   # cell C
```
Monitor:
```bash
squeue -u $USER
tail -f logs/cgair_*_0.out
sacct -j <jobid> --format=JobID,State,Elapsed,ExitCode
```
Exit codes: `3` = pin check failed, `4` = preflight failed (nothing was spent on
trials), `2` = no key exported.

When a job ends, the log already shows the report and the proxy audit. Rerun them with:
```bash
ls experiments/                                  # air-glm-mswe__<hash>/  air-deepseek-mswe__<hash>/
python -m cg.report experiments/air-glm-mswe__*/
python -m cg.proxy_audit experiments/air-glm-mswe__*/     # did reasoning_effort / seed / x-obleth-boons reach Air on EVERY request?
```
Then measure individual completion. This is evaluation only, with no new generations:
```bash
MODE=standalone CG_EXP_DIR=$(ls -d experiments/air-glm-mswe__*/) sbatch scripts/run_eval_cpu.sbatch
MODE=standalone CG_EXP_DIR=$(ls -d experiments/air-deepseek-mswe__*/) sbatch scripts/run_eval_cpu.sbatch
python -m cg.report experiments/air-glm-mswe__*/          # indA / indB columns now filled
python -m cg.aggregate experiments/air-glm-mswe__*/       # -> dataset.jsonl
```

**Resume / retry:** resubmit the same command. Finished trials are skipped. Trials with
infrastructure failures retry up to `max_attempts` (3), and every attempt is kept in
`attempts_shard*.jsonl`. A trial that exhausts its attempts is reported in the `infra`
column as **missing**, never as a coding failure. On SIGUSR1 near the time limit, the
job flushes its backup and calls `scontrol requeue` explicitly. Confirm with `sacct`.
If the requeue did not happen, resubmit; it is safe.

## 8. Pilot stage 2: 8 development pairs
Only if stage 1 produced patches, evaluator outcomes, and a clean proxy audit:
```bash
CG_CONFIG=config/air_glm_mswe.yaml      CG_LIMIT=8 sbatch --array=0-1%2 scripts/run_sol_api.sbatch
CG_CONFIG=config/air_deepseek_mswe.yaml CG_LIMIT=8 sbatch --array=0-1%2 scripts/run_sol_api.sbatch
```
`--array=0-1%2` splits the 8 pairs into 2 shards (keeping about 4 concurrent requests
per model). The stage-1 trials are reused, not rerun, because it is the same experiment
directory.

Cells B and D (OpenCode) need `cg/opencode_adapter.py`, which is not written yet. See
[OPENCODE_ADAPTER.md](OPENCODE_ADAPTER.md). Until then, `harness: opencode` exits with
a clear error.

## 9. Optional: local Gaudi reference (Qwen2.5-Coder-32B)
```bash
CG_CONFIG=config/gaudi_qwen32b.yaml CG_LIMIT=2 sbatch scripts/run_sol_gaudi.sbatch        # TP=4
CG_CONFIG=config/gaudi_qwen32b.yaml CG_LIMIT=2 sbatch -G 2 scripts/run_sol_gaudi.sbatch   # TP=2
cat experiments/gaudi-qwen32b__*/env/gaudi_job*.json      # actual TP, vLLM version, HF revision
```
The job fails (exit 4) if the server never serves the model, or if the tool loop fails
within `CG_READY_WAIT` (default 4200 s). It does not fall through to trials.

## 10. Retrieve results
Small records (rows, attempts, notes, manifests, proxy logs) are backed up to
`$CG_DURABLE_DIR` (default `~/collisionguard_results`), and each job verifies the
backup. The large CooperBench logs (trajectories, patches, raw `eval.json`) stay on
/scratch, which is purged. Archive them:
```bash
cd /scratch/$USER/collisionguard
tar czf /scratch/$USER/cg_$(date +%F).tgz experiments/      # then, from your laptop:
# rsync -avP <asurite>@sol.asu.edu:/scratch/<asurite>/cg_YYYY-MM-DD.tgz .
```

## Troubleshooting
| Symptom | Where to look |
|---|---|
| `cooperbench does not match config/pins.yaml` | rerun `bash scripts/sol_setup.sh` |
| preflight `FAIL models` 401 | key not exported in this shell |
| preflight `FAIL tool_call` | model answered in prose → try `--tool-choice required` (§5) |
| trials all `no_eval_json` | `experiments/<exp>/trial_logs/<run>.log` (full cooperbench output) |
| note arm skipped for a pair | `experiments/<exp>/notes_status.jsonl` (`blocked` + the planner errors) |
| `PROXY AUDIT FAILED` | a setting was dropped (litellm `drop_params`); see `observed_request_keys` |
| leftover containers | `apptainer instance list` — ours are named `cg<jobid>-...` and cleaned per trial |
