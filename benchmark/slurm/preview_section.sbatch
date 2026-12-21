#!/bin/bash
# Section preview (plan §4.2): per-tile max projections + mosaic, for placing crops. CPU, amd only.
# Reads every tile of the configured section once (one at a time per worker, temp files deleted).
#   All tiles:  sbatch benchmark/slurm/preview_section.sbatch
#   Smoke:      sbatch --export=ALL,TILES="0050" benchmark/slurm/preview_section.sbatch
#SBATCH --job-name=cp_preview
#SBATCH --account=rcc-staff
#SBATCH --partition=amd
#SBATCH --cpus-per-task=16
#SBATCH --mem=96G
#SBATCH --time=01:30:00
#SBATCH --output=/scratch/midway3/mehta5/confocal_pilot/logs/%x_%j.out
set -euo pipefail
source "${SLURM_SUBMIT_DIR}/benchmark/env/_hpc_env.sh"
# 8 parallel bfconvert JVMs at 4 GB heap each, plus the Python side holding one tile each.
export BF_MAX_MEM=4g
ONLY=$([ -n "${TILES:-}" ] && echo "--only ${TILES}" || echo "")
/usr/bin/time -v python "${BENCH_DIR}/scripts/preview_section.py" --config "${BENCH_DIR}/config/pilot.yaml" --workers 8 ${ONLY}
