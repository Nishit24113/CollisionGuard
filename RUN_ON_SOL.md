# Running CollisionGuard on ASU Sol — step by step

ASU Sol access pattern: SSH to `sol.asu.edu`, work under `/scratch/$USER`, upload with `scp`/`rsync`, submit jobs with `sbatch`, and use Apptainer for containers (Sol has no Docker daemon).

> Replace `<asurite>` with your ASU id and `<your_slurm_account>` with your course Slurm account (from `myaccounts`). Fill the `TODO` lines in the sbatch files before submitting (see step 4).

## 1. Connect
```bash
# off campus: start Cisco AnyConnect VPN (sslvpn.asu.edu) + Duo first
ssh <asurite>@sol.asu.edu
# which account/QoS/GPU am I allowed? (fills the sbatch TODOs)
myaccounts
sinfo -o "%P %G" | grep -i -e a100 -e gaudi
```
(No-VPN option: the web portal at https://sol.asu.edu → "Sol Shell Access".)

## 2. One-time environment setup (on a login node)
```bash
mkdir -p /scratch/$USER/collisionguard/{logs,runs,notes,hf_cache}
cd /scratch/$USER/collisionguard
module load mamba/latest
mamba create -p /scratch/$USER/collisionguard/env python=3.12 -y
source activate /scratch/$USER/collisionguard/env
pip install cooperbench
cooperbench prepare                      # downloads the benchmark into ./cooperbench/dataset
```

## 3. Upload this code (from your laptop / Git Bash)
```bash
rsync -avP ~/Desktop/Data_mining_project/collisionguard/ \
      <asurite>@sol.asu.edu:/scratch/<asurite>/collisionguard/
# then on Sol:  source activate .../env && pip install -r collisionguard/requirements.txt
```

## 4. Fill the 3 TODO lines in the sbatch files
In `scripts/run_sol_a100.sbatch` (and the gaudi one):
- `-A class_<cse572_fall2026>`  → your exact account from `myaccounts`
- `--gres=gpu:a100:1`           → confirm the label from `sinfo -o "%P %G"`
- `--mail-user=<asurite>@asu.edu`

## 5. Build the Apptainer image(s) for your pilot tasks (Sol has no Docker)
```bash
bash scripts/build_apptainer.sh dottxt_ai_outlines_task task1371   # one per task you'll run
```

## 6. Pilot (TODAY's milestone: environment validation + a few pairs)
```bash
export CG_API_BASE=http://127.0.0.1:8000/v1       # self-contained job serves locally
# dry-run first: confirm the cooperbench commands (see INTEGRATION.md §VERIFY)
python -m cg.run_experiment --subset flash --limit 1 --reps 1 \
       --conditions no_note note --out runs/pilot.jsonl --dry-run

# real pilot: one small array shard, 50-pair 'flash' subset
CG_SUBSET=flash CG_PAIRS_PER_TASK=4 sbatch --array=0-1%2 scripts/run_sol_a100.sbatch
```

## 7. Monitor + get notified
```bash
squeue -u $USER                                   # queue state
tail -f /scratch/$USER/collisionguard/logs/cg_*_*.out
sacct -j <jobid> --format=JobID,State,Elapsed,MaxRSS,ExitCode
seff <jobid>                                      # efficiency after it ends
```
Email arrives on **BEGIN / END / FAIL / REQUEUE / TIME_LIMIT** (the `--mail-type` line).

## 8. Why you won't lose results (the Gaudi-preempt concern)
Each job is **self-contained and resumable**:
- `cg.run_experiment` appends **one JSONL row per trial immediately**, and on restart **skips trials already in the output** → nothing is recomputed.
- The job runs a **background rsync every 120s** copying `runs/` + `notes/` to **`$HOME/collisionguard_results/`** (home is backed up and is NOT purged like /scratch).
- `#SBATCH --requeue` + `--signal=B:USR1@120`: if you're preempted (e.g. a Gaudi node reclaimed after hours), SLURM sends `SIGUSR1` 120s before the kill; the job **flushes a final backup**, then SLURM **auto-requeues** it and it **resumes** from the last completed trial.
So a job that waits 8–10h, starts on Gaudi, then dies mid-run keeps every finished trial in `$HOME/collisionguard_results/runs/` and continues where it left off on requeue.

## 9. Retrieve results (to your laptop)
```bash
rsync -avP <asurite>@sol.asu.edu:/scratch/<asurite>/collisionguard/runs/ ./runs/
# or the durable copy:
rsync -avP <asurite>@sol.asu.edu:~/collisionguard_results/runs/ ./runs/
```
Merge the per-shard `shard_*.jsonl` for analysis (Krish's predictors read these rows).

## Scaling past the pilot
- `lite` subset = 100 pairs; `all` = 652. Set `CG_SUBSET` and size the array so `array_size * CG_PAIRS_PER_TASK >= #pairs`.
- Split shards across the team (each person submits a disjoint `--array` range) so the work divides evenly.
- Prefer **A100** (`run_sol_a100.sbatch`). Only try **Gaudi** (`run_sol_gaudi.sbatch`) if A100 queues are long AND the Gaudi serve actually comes up (watch `logs/serve_*.log`); results format is identical.
