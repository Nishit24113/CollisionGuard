#!/usr/bin/env bash
# One-time (idempotent) CollisionGuard setup on ASU Sol. Run on a LOGIN node from the
# repo root, which must be /scratch/$USER/collisionguard:
#
#     cd /scratch/$USER/collisionguard && bash scripts/sol_setup.sh
#
# 1. conda env at ./env (Python 3.12)       2. pinned controller deps
# 3. pristine cooperbench==0.0.29, then patch set V2, then the pin check
# 4. `cooperbench prepare` -> ./dataset     5. model-free test suite
# 6. provenance record -> logs/setup_provenance.json
set -euo pipefail
WORK="/scratch/$USER/collisionguard"
if [ "$(pwd -P)" != "$(cd "$WORK" 2>/dev/null && pwd -P)" ]; then
  echo "!! run from $WORK (the repo must be cloned there; configs assume it)"; exit 2
fi
mkdir -p logs sif experiments notes_v2 hf_cache .apptainer/cache .apptainer/tmp

module load mamba/latest
eval "$(conda shell.bash hook)"
if [ ! -x env/bin/python ]; then
  echo ">> creating env (python 3.12)"
  mamba create -y -p "$WORK/env" python=3.12
fi
conda activate "$WORK/env"
export PATH="$WORK/env/bin:$PATH"

echo ">> installing controller requirements"
pip install -q -r requirements.txt
# Always restore PRISTINE upstream files before patching (an older V1 patch is refused).
pip install -q --force-reinstall --no-deps cooperbench==0.0.29
bash scripts/patch_cooperbench.sh
python -m cg.provenance --check

if [ ! -d dataset ]; then
  echo ">> cooperbench prepare (downloads the benchmark into ./dataset)"
  cooperbench prepare
fi
[ -f dataset/subsets/flash.json ] || { echo "!! dataset/subsets/flash.json missing after prepare"; exit 1; }

echo ">> model-free test suite"
python -m pytest -q tests

python -m cg.provenance --record logs/setup_provenance.json
chmod +x scripts/docker2apptainer
echo
echo "setup OK. Next: build images (sbatch scripts/build_sif_job.sbatch config/images.txt),"
echo "then the evaluator gate (MODE=controls sbatch scripts/run_eval_cpu.sbatch). See docs/SOL_RUNBOOK.md"
