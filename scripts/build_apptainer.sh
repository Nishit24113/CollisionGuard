#!/usr/bin/env bash
# Convert a CooperBench per-task Docker image to an Apptainer .sif (Sol has no Docker daemon).
# Usage: bash scripts/build_apptainer.sh <repo_dir> <taskN>
#   e.g. bash scripts/build_apptainer.sh dottxt_ai_outlines_task task1371
#
# Image naming (from CooperBench utils.get_image_name):
#   <REGISTRY>/<PREFIX>-<repo_clean>:<taskN>
#   repo_clean = repo_dir without "_task", underscores -> hyphens
set -euo pipefail

REPO_DIR="${1:?repo dir, e.g. dottxt_ai_outlines_task}"
TASK="${2:?task id, e.g. task1371}"

REGISTRY="${CG_REGISTRY:-akhatua}"
PREFIX="${CG_IMAGE_PREFIX:-cooperbench}"
REPO_CLEAN="$(echo "$REPO_DIR" | sed 's/_task$//; s/_/-/g')"
DOCKER_REF="docker://${REGISTRY}/${PREFIX}-${REPO_CLEAN}:${TASK}"

SIF_DIR="${CG_SIF_DIR:-/scratch/$USER/collisionguard/sif}"
SIF="${SIF_DIR}/${PREFIX}-${REPO_CLEAN}-${TASK}.sif"
mkdir -p "$SIF_DIR"

module load apptainer 2>/dev/null || true
# mksquashfs (squashfs-tools) is needed to build a .sif but is often not on the
# login-node PATH on Sol — it usually lives in /usr/sbin or /sbin.
export PATH="$PATH:/usr/sbin:/sbin"
export APPTAINER_CACHEDIR="/scratch/$USER/.apptainer/cache"
export APPTAINER_TMPDIR="/scratch/$USER/.apptainer/tmp"
mkdir -p "$APPTAINER_CACHEDIR" "$APPTAINER_TMPDIR"

SBX="${SIF%.sif}.sandbox"
if [ -f "$SIF" ]; then echo "exists: $SIF"; exit 0; fi
if [ -d "$SBX" ]; then echo "exists: $SBX"; exit 0; fi

if command -v mksquashfs >/dev/null 2>&1; then
  echo "Building $SIF  from  $DOCKER_REF"
  apptainer build "$SIF" "$DOCKER_REF"
  ART="$SIF"
else
  # No mksquashfs anywhere → build a SANDBOX DIRECTORY (no compression needed).
  # Works identically with `apptainer exec`; use --writable-tmpfs at run time so
  # each trial gets an ephemeral overlay and the sandbox stays clean.
  echo "mksquashfs not found; building sandbox dir instead:  $SBX"
  apptainer build --sandbox "$SBX" "$DOCKER_REF"
  ART="$SBX"
fi
echo "OK: $ART"
echo
echo "Run the task's test runner inside it like:"
echo "  apptainer exec --writable-tmpfs \"$ART\" /usr/local/bin/runner.sh <tests.patch> [feature.patch]"
