#!/bin/bash
# Step 3b (plan §4.3): Cellpose-SAM on ONE RTX 6000, midway3-0282 only (reservation mehta5_206).
#   GPU/API check:  sbatch --export=ALL,CHECK_ONLY=1 benchmark/slurm/03b_cpsam.sbatch
#   One crop:       sbatch --export=ALL,CROP=smoke_G003_0050 benchmark/slurm/03b_cpsam.sbatch
#   A variant:      sbatch --export=ALL,CROP=<id>,VARIANT=pc2d_d53 benchmark/slurm/03b_cpsam.sbatch
# Results go to results/<cellpose.model>[-<variant>]/<crop>/ (variants in config cellpose.variants).
#SBATCH --job-name=cp_03b_cpsam
#SBATCH --account=rcc-staff
#SBATCH --partition=gpu
#SBATCH --reservation=mehta5_206
#SBATCH --nodelist=midway3-0282
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=48G
#SBATCH --time=01:00:00
#SBATCH --output=/scratch/midway3/mehta5/confocal_pilot/logs/%x_%j.out
set -euo pipefail
source "${SLURM_SUBMIT_DIR}/benchmark/env/_hpc_env.sh" gpu
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv
if [ "${CHECK_ONLY:-0}" = 1 ]; then
  ARGS="--check-only"
else
  : "${CROP:?set CROP=<crop_id> or CHECK_ONLY=1}"
  ARGS="--crop ${CROP} --variant ${VARIANT:-base}"
fi
/usr/bin/time -v python "${BENCH_DIR}/scripts/03b_vfm_segment.py" --config "${BENCH_DIR}/config/pilot.yaml" ${ARGS}
