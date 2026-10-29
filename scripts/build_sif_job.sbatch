#!/bin/bash
#SBATCH --job-name=cg-build
#SBATCH --partition=general
#SBATCH --qos=class
#SBATCH -A <your_slurm_account>             # TODO: your course Slurm account from `myaccounts`
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --time=0-04:00:00
#SBATCH --output=/scratch/%u/collisionguard/logs/build_%j.out
#SBATCH --error=/scratch/%u/collisionguard/logs/build_%j.err
#SBATCH --mail-type=END,FAIL
#SBATCH --mail-user=<asurite>@asu.edu       # TODO: your ASU email
set -uo pipefail

# Build ALL task images to .sif in ONE CPU job (no GPU). Extraction happens on
# NODE-LOCAL disk (fast for the images' many small files); only the finished
# single-file .sif is moved to /scratch. Reads a list of "repo_dir taskN" lines.
#   sbatch scripts/build_sif_job.sbatch [config/images.txt]

WORK="/scratch/$USER/collisionguard"
module load mamba/latest
source activate "$WORK/env"                 # provides mksquashfs
module load apptainer 2>/dev/null || true
export PATH="$PATH:/usr/sbin:/sbin"
export APPTAINER_CACHEDIR="$WORK/.apptainer/cache"   # warm pull cache

LIST="${1:-$WORK/config/images.txt}"
REG="${CG_REGISTRY:-akhatua}"
PFX="${CG_IMAGE_PREFIX:-cooperbench}"
mkdir -p "$WORK/sif" "$WORK/logs"

LOCAL="${TMPDIR:-/tmp}/cgbuild.$SLURM_JOB_ID"
mkdir -p "$LOCAL"
export APPTAINER_TMPDIR="$LOCAL"
trap 'rm -rf "$LOCAL"' EXIT

echo "Building images from $LIST  ($(date))"
while read -r RD TK _rest; do
  [ -z "${RD:-}" ] && continue
  case "$RD" in \#*) continue ;; esac
  CLEAN="$(echo "$RD" | sed 's/_task$//; s/_/-/g')"
  OUT="$WORK/sif/${PFX}-${CLEAN}-${TK}.sif"
  if [ -f "$OUT" ]; then echo "skip (exists): $OUT"; continue; fi
  REF="docker://${REG}/${PFX}-${CLEAN}:${TK}"
  echo "=== $OUT  <-  $REF ==="
  if apptainer build "$LOCAL/img.sif" "$REF"; then
    mv "$LOCAL/img.sif" "$OUT" && echo "OK $OUT"
  else
    echo "FAIL $REF"
  fi
  rm -rf "$LOCAL"/* 2>/dev/null || true
done < "$LIST"
echo "all images done ($(date))"
ls -la "$WORK/sif/"
