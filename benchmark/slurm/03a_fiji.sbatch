#!/bin/bash
# Step 3a (plan §4.3): headless Fiji baseline on one crop. CPU, amd partition only.
#   sbatch --export=ALL,CROP=smoke_G003_0050[,VARIANT=otsu_o3_d2] benchmark/slurm/03a_fiji.sbatch
# Threads = --cpus-per-task; keep it equal to fiji.threads in pilot.yaml for the projection.
#SBATCH --job-name=cp_03a_fiji
#SBATCH --account=rcc-staff
#SBATCH --partition=amd
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=01:00:00
#SBATCH --output=/scratch/midway3/mehta5/confocal_pilot/logs/%x_%j.out
set -euo pipefail
: "${CROP:?set CROP=<crop_id>}"
source "${SLURM_SUBMIT_DIR}/benchmark/env/_hpc_env.sh"
/usr/bin/time -v python "${BENCH_DIR}/scripts/03a_run_fiji.py" --config "${BENCH_DIR}/config/pilot.yaml" --crop "${CROP}" --variant "${VARIANT:-base}"
