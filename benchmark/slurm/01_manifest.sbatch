#!/bin/bash
# Step 1 (plan §4.1): metadata manifest + overlap check. CPU, amd partition only.
#   Smoke:  sbatch --export=ALL,SMOKE=1 benchmark/slurm/01_manifest.sbatch   (1 tile)
#   Full:   sbatch benchmark/slurm/01_manifest.sbatch                        (98 G003 tiles, metadata only)
#SBATCH --job-name=cp_01_manifest
#SBATCH --account=rcc-staff
#SBATCH --partition=amd
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=00:30:00
#SBATCH --output=/scratch/midway3/mehta5/confocal_pilot/logs/%x_%j.out
set -euo pipefail
source "${SLURM_SUBMIT_DIR}/benchmark/env/_hpc_env.sh"
LIMIT=$([ "${SMOKE:-0}" = 1 ] && echo "--limit 1" || echo "")
/usr/bin/time -v python "${BENCH_DIR}/scripts/01_manifest.py" --config "${BENCH_DIR}/config/pilot.yaml" ${LIMIT} --workers "${SLURM_CPUS_PER_TASK}"
