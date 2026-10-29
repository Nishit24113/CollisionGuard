#!/bin/bash
#SBATCH --job-name=cg-gaudi
#SBATCH --partition=gaudi                    # Habana Gaudi2 (hl225) — your proven partition
#SBATCH --qos=class_gaudi                    # TODO: confirm CSE 572 has a gaudi grant
#SBATCH -A class_<cse572_fall2026>           # TODO: exact account from `myaccounts`
#SBATCH --nodes=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=60G
#SBATCH --gres=gpu:hl225:1                    # Gaudi2, as in your Sem-2 MedAgent scripts
#SBATCH --time=1-00:00:00
#SBATCH --array=0-7%4
#SBATCH --requeue
#SBATCH --signal=B:USR1@120
#SBATCH --open-mode=append
#SBATCH --output=/scratch/%u/collisionguard/logs/cg_%A_%a.out
#SBATCH --error=/scratch/%u/collisionguard/logs/cg_%A_%a.err
#SBATCH --mail-type=BEGIN,END,FAIL,REQUEUE,TIME_LIMIT
#SBATCH --mail-user=<asurite>@asu.edu         # TODO

# Gaudi variant. Serving Qwen on Gaudi needs the vllm-gaudi plugin + the Habana
# runtime (your prior setup: habana_frameworks via PYTHONPATH, pinned transformers).
# VERIFY the server actually comes up (watch logs/serve_*.log) before launching
# the full array — Gaudi serving is fussier than A100. If it won't serve, use
# run_sol_a100.sbatch instead; results format is identical.
export CG_ENGINE=vllm_gaudi
export CG_SUBSET="${CG_SUBSET:-flash}"
export CG_PAIRS_PER_TASK="${CG_PAIRS_PER_TASK:-16}"
export CG_CONDITIONS="no_note note"
export CG_REPS=3

if [ -f "$SLURM_SUBMIT_DIR/scripts/cg_job_body.sh" ]; then
  source "$SLURM_SUBMIT_DIR/scripts/cg_job_body.sh"
else
  source "/scratch/$USER/collisionguard/scripts/cg_job_body.sh"
fi
