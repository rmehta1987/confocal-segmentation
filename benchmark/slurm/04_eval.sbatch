#!/bin/bash
# Step 4 (plan §4.4): scoring, runtime projection, decision. CPU, amd partition only.
#   Smoke (synthetic data + unit tests):  sbatch --export=ALL,SYNTHETIC=1 benchmark/slurm/04_eval.sbatch
#   Real (needs annotated test crops):    sbatch benchmark/slurm/04_eval.sbatch
#SBATCH --job-name=cp_04_eval
#SBATCH --account=rcc-staff
#SBATCH --partition=amd
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=00:30:00
#SBATCH --output=/scratch/midway3/mehta5/confocal_pilot/logs/%x_%j.out
set -euo pipefail
source "${SLURM_SUBMIT_DIR}/benchmark/env/_hpc_env.sh"
if [ "${SYNTHETIC:-0}" = 1 ]; then
  python -m pytest -q "${BENCH_DIR}/tests"
  python "${BENCH_DIR}/scripts/04_evaluate.py" --config "${BENCH_DIR}/config/pilot.yaml" --synthetic
else
  python "${BENCH_DIR}/scripts/04_evaluate.py" --config "${BENCH_DIR}/config/pilot.yaml"
fi
