#!/bin/bash
#SBATCH --job-name=cg-eval
#SBATCH --partition=general
#SBATCH --qos=class
#SBATCH -A <your_slurm_account>             # TODO: your course Slurm account (from `myaccounts`)
#SBATCH --nodes=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=08:00:00
#SBATCH --output=/scratch/%u/collisionguard/logs/cgeval_%x_%j.out
#SBATCH --error=/scratch/%u/collisionguard/logs/cgeval_%x_%j.out
#SBATCH --mail-type=END,FAIL
#SBATCH --mail-user=<asurite>@asu.edu       # TODO: your ASU email
#
# CPU-only evaluator jobs: NO model, no GPU/HPU. Needs the task .sif images.
#   MODE=controls   Priority-0 gate on real images (cg.controls). Exit 1 = gate failed.
#                   CG_SUBSET (flash), CG_REPOS ("" = all), CG_CONTROLS_OUT
#   MODE=standalone individual completion for an experiment's existing patches
#                   CG_EXP_DIR=/scratch/$USER/collisionguard/experiments/<exp>   (required)
# Examples:
#   MODE=controls CG_REPOS="pallets_jinja_task" sbatch scripts/run_eval_cpu.sbatch
#   MODE=standalone CG_EXP_DIR=$PWD/experiments/air-glm-mswe__abc123 sbatch scripts/run_eval_cpu.sbatch
set -uo pipefail
WORK="/scratch/$USER/collisionguard"
source "$WORK/scripts/lib_cg.sh"
cg_env
trap 'cg_stop_job_instances' EXIT TERM
MODE="${MODE:?set MODE=controls|standalone}"
echo ">> cg-eval MODE=$MODE job=$SLURM_JOB_ID host=$(hostname) $(date)"
python -m cg.provenance --check || exit 3

case "$MODE" in
  controls)
    OUT="${CG_CONTROLS_OUT:-$WORK/experiments/controls_${CG_SUBSET:-flash}_${SLURM_JOB_ID}}"
    python -m cg.controls --dataset "$WORK/dataset" --subset "${CG_SUBSET:-flash}" \
        ${CG_REPOS:+--repos $CG_REPOS} --out "$OUT"
    RC=$?
    cg_backup "$OUT"; cg_verify_backup "$OUT"
    ;;
  standalone)
    : "${CG_EXP_DIR:?set CG_EXP_DIR to an experiment directory}"
    python -m cg.standalone "$CG_EXP_DIR" --dataset "$WORK/dataset" \
        --shard "${SLURM_ARRAY_TASK_ID:-0}" --num-shards "${SLURM_ARRAY_TASK_COUNT:-1}"
    RC=$?
    cg_backup "$CG_EXP_DIR"; cg_verify_backup "$CG_EXP_DIR"
    ;;
  *) echo "!! unknown MODE=$MODE"; exit 2 ;;
esac
echo "==== cg-eval $MODE done rc=$RC $(date) ===="
exit $RC
