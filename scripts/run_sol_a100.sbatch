#!/bin/bash
#SBATCH --job-name=cg-a100
#SBATCH --partition=general                 # long GPU jobs (htc caps at 4h)
#SBATCH --qos=class                         # TODO: confirm CSE 572 QoS via `myaccounts`
#SBATCH -A <your_slurm_account>             # TODO: your course Slurm account from `myaccounts` (QOS: class)
#SBATCH --nodes=1
#SBATCH --cpus-per-task=16
#SBATCH --mem=128G
#SBATCH --gres=gpu:a100:1                    # TODO: confirm label via `sinfo -o "%P %G"`
#SBATCH --time=06:00:00                      # class QoS: MaxTRESRunMinsPU gpu=960, so keep GPUs*minutes <= 960
#SBATCH --array=0-7%2                        # %2 = class MaxJobsPU (2 GPU jobs at once). 2*360min=720 <= 960 OK. Resumes on resubmit.
#SBATCH --requeue                            # <-- auto-restart if preempted (resumes via JSONL)
#SBATCH --signal=B:USR1@120                  # <-- SIGUSR1 120s before kill so we flush results
#SBATCH --open-mode=append                   # keep logs across requeues
#SBATCH --output=/scratch/%u/collisionguard/logs/cg_%A_%a.out
#SBATCH --error=/scratch/%u/collisionguard/logs/cg_%A_%a.err
#SBATCH --mail-type=BEGIN,END,FAIL,REQUEUE,TIME_LIMIT   # email on start/finish/fail/requeue/timeout
#SBATCH --mail-user=<asurite>@asu.edu       # TODO: your ASU email

# Self-contained + robust: serves Qwen2.5-Coder on this A100, runs this shard's
# pairs, backs up results continuously, survives preemption + requeue.
export CG_ENGINE=vllm_cuda
export CG_SUBSET="${CG_SUBSET:-flash}"       # flash(50) for pilot; lite(100) / all(652) later
export CG_PAIRS_PER_TASK="${CG_PAIRS_PER_TASK:-16}"
export CG_CONDITIONS="no_note note"
export CG_REPS=3

# SLURM copies this script to a private spool dir, so $0's dir has no helper.
# Source by real path (prefer the submit dir, fall back to the scratch repo).
if [ -f "$SLURM_SUBMIT_DIR/scripts/cg_job_body.sh" ]; then
  source "$SLURM_SUBMIT_DIR/scripts/cg_job_body.sh"
else
  source "/scratch/$USER/collisionguard/scripts/cg_job_body.sh"
fi
