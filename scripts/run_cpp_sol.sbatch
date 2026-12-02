#!/usr/bin/env bash
# Submit with your actual Sol account, from this repository root.
# mkdir -p logs
# sbatch --account=YOUR_ACCOUNT --export=ALL scripts/run_cpp_sol.sbatch
#SBATCH --job-name=cg-cpp-v1
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=4G
#SBATCH --time=04:00:00
#SBATCH --array=0-3
#SBATCH --output=logs/cpp-%A_%a.out

set -euo pipefail
: "${CPP_MANIFEST:?Set CPP_MANIFEST to the prepared pairs.jsonl}"
: "${CPP_OUT:?Set CPP_OUT to the common output directory for this worker}"
: "${CG_API_KEY:?Export your existing Voyager/Air key in CG_API_KEY}"
if [[ -n "${CPP_VENV:-}" ]]; then
  source "${CPP_VENV}/bin/activate"
fi

python -m cg.cpp run \
  --manifest "${CPP_MANIFEST}" \
  --config "${CPP_CONFIG:-config/cpp_v1.yaml}" \
  --out "${CPP_OUT}" \
  --methods cpp direct matched \
  --shard-index "${SLURM_ARRAY_TASK_ID}" \
  --shard-count 4 \
  --max-api-attempts "${CPP_MAX_API_ATTEMPTS:-1100}"
