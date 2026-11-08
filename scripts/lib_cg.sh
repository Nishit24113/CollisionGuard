# Shared helpers for CollisionGuard Slurm launchers. Source with:
#     source "$WORK/scripts/lib_cg.sh"
# Expects WORK (repo root on /scratch). Never echoes API keys.

cg_env() {
  module load mamba/latest 2>/dev/null || true
  eval "$(conda shell.bash hook 2>/dev/null)" 2>/dev/null || true
  source activate "$WORK/env" 2>/dev/null || conda activate "$WORK/env"
  export PATH="$WORK/env/bin:$PATH"
  module load apptainer 2>/dev/null || true
  export CG_SIF_DIR="$WORK/sif"
  export APPTAINER_CACHEDIR="$WORK/.apptainer/cache" APPTAINER_TMPDIR="$WORK/.apptainer/tmp"
  mkdir -p "$APPTAINER_CACHEDIR" "$APPTAINER_TMPDIR" "$WORK/logs"
  export MSWEA_DOCKER_EXECUTABLE="$WORK/scripts/docker2apptainer"
  chmod +x "$MSWEA_DOCKER_EXECUTABLE" 2>/dev/null || true
  export HF_HOME="$WORK/hf_cache"
  # Scope every Apptainer instance this job starts (see cg/apptainer_backend.py)
  export CG_JOB_PREFIX="cg${SLURM_JOB_ID:-local}-"   # trailing dash: cg12- must not match cg123-
  cd "$WORK"
}

# Stop ONLY this job's instances (never `apptainer instance stop -a`).
cg_stop_job_instances() {
  apptainer instance list 2>/dev/null | awk -v p="$CG_JOB_PREFIX" 'NR>1 && index($1,p)==1 {print $1}' \
    | while read -r n; do apptainer instance stop "$n" >/dev/null 2>&1 || true; done
}

# Durable backup of the SMALL experiment records (rows, attempts, notes, identity,
# manifest, proxy logs, env). Large cooperbench logs (cglogs/, views/) stay on
# /scratch: archive them yourself (see docs/SOL_RUNBOOK.md, "Retrieve").
# CG_DURABLE_DIR defaults to $HOME/collisionguard_results (backed up, small quota).
CG_DURABLE_DIR="${CG_DURABLE_DIR:-$HOME/collisionguard_results}"
cg_backup() {
  local src="$1"; [ -d "$src" ] || return 0
  local dst="$CG_DURABLE_DIR/$(basename "$src")"
  mkdir -p "$dst"
  rsync -a --include='*/' --include='*.jsonl' --include='*.json' --include='*.yaml' \
        --exclude='views/***' --exclude='cglogs/***' --exclude='agent_configs/***' \
        --exclude='trial_logs/***' --exclude='*' "$src/" "$dst/" 2>/dev/null || true
}
# Verify: a checksum dry-run must find NOTHING left to copy. Returns 1 otherwise.
cg_verify_backup() {
  local src="$1"; [ -d "$src" ] || return 0
  local dst="$CG_DURABLE_DIR/$(basename "$src")"
  local pending
  pending=$(rsync -anc --out-format='%n' --include='*/' --include='*.jsonl' --include='*.json' \
            --include='*.yaml' --exclude='views/***' --exclude='cglogs/***' \
            --exclude='agent_configs/***' --exclude='trial_logs/***' --exclude='*' \
            "$src/" "$dst/" 2>/dev/null | grep -v '/$' || true)
  if [ -n "$pending" ]; then
    echo "!! backup INCOMPLETE for $src -> $dst; pending:"; echo "$pending" | head; return 1
  fi
  echo ">> backup verified: $src -> $dst"
}

# Explicit requeue on SIGUSR1 (sent 120s before the time limit by --signal=B:USR1@120).
# A time-limit kill does NOT requeue by itself; --requeue only covers preemption/node
# failure. We request it explicitly and log the outcome. Check with `sacct -j <id>`.
cg_requeue() {
  if [ -n "${SLURM_JOB_ID:-}" ]; then
    local id="${SLURM_ARRAY_JOB_ID:+${SLURM_ARRAY_JOB_ID}_${SLURM_ARRAY_TASK_ID}}"
    id="${id:-$SLURM_JOB_ID}"
    if scontrol requeue "$id"; then echo ">> requeue requested for $id"
    else echo "!! scontrol requeue $id FAILED: resubmit manually (resume is safe)"; fi
  fi
}

cg_free_port() {
  local p=$(( ${1:-18000} + (${SLURM_JOB_ID:-0} % 1500) ))
  while (exec 3<>/dev/tcp/127.0.0.1/"$p") 2>/dev/null; do exec 3>&- 3<&-; p=$((p+1)); done
  echo "$p"
}
