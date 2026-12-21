#!/bin/bash
# Step 2 (plan §4.2): bfconvert crops + intensity stats. CPU, amd partition only.
#   Smoke:  sbatch --export=ALL,CROPS=smoke_G003_0050 benchmark/slurm/02_crops.sbatch
#   All:    sbatch benchmark/slurm/02_crops.sbatch
#SBATCH --job-name=cp_02_crops
#SBATCH --account=rcc-staff
#SBATCH --partition=amd
#SBATCH --cpus-per-task=2
#SBATCH --mem=16G
#SBATCH --time=00:30:00
#SBATCH --output=/scratch/midway3/mehta5/confocal_pilot/logs/%x_%j.out
set -euo pipefail
source "${SLURM_SUBMIT_DIR}/benchmark/env/_hpc_env.sh"
ONLY=$([ -n "${CROPS:-}" ] && echo "--only ${CROPS}" || echo "")
/usr/bin/time -v python "${BENCH_DIR}/scripts/02_extract_crops.py" --config "${BENCH_DIR}/config/pilot.yaml" ${ONLY}
