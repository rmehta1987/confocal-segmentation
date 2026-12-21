#!/bin/bash
# Canonical Confocal pilot-benchmark environment activation on RCC Midway3.
# SOURCE this (do not execute) so module/mamba setup lands in the caller's shell.
# Mirrors L2LGWAS_DFE/scripts/_hpc_env.sh. Every sbatch script sources this file;
# do not repeat these lines elsewhere. Pass "gpu" to also load CUDA.
#
#   source benchmark/env/_hpc_env.sh        # CPU (amd partition)
#   source benchmark/env/_hpc_env.sh gpu    # CPU + cuda/12.6 (midway3-0282)
#
CONFOCAL_ROOT="${CONFOCAL_ROOT:-/project/rcc/mehta5/Confocal}"
export CONFOCAL_ROOT
CONFOCAL_ENV="${CONFOCAL_ROOT}/.confocal"

# Home quota is nearly full (docs/pilot_benchmark_plan.md §6.2): every cache that
# defaults to ~ is redirected to /project before anything is imported or installed.
CACHE="${CONFOCAL_ROOT}/.cache"
export MAMBA_ROOT_PREFIX="${CACHE}/mamba"
export CONDA_PKGS_DIRS="${CACHE}/conda_pkgs"
export PIP_CACHE_DIR="${CACHE}/pip"
export XDG_CACHE_HOME="${CACHE}/xdg"
export TORCH_HOME="${CACHE}/torch"
export HF_HOME="${CACHE}/huggingface"
export CELLPOSE_LOCAL_MODELS_PATH="${CACHE}/cellpose_models"
export MPLCONFIGDIR="${CACHE}/matplotlib"
# Fiji's JVM writes prefs and plugin caches under ~/.imagej and ~/.java by default.
# Set, not append: with --export=ALL a job would otherwise inherit the login shell's value.
export _JAVA_OPTIONS="-Duser.home=${CACHE}/java_home -Djava.io.tmpdir=${TMPDIR:-${CACHE}/tmp}"
mkdir -p "${CACHE}/tmp"

module load python/miniforge-25.3.0
eval "$(mamba shell hook --shell bash)"
mamba activate "${CONFOCAL_ENV}"
# Fail loudly if activation did not take; otherwise jobs silently run on the
# system Python 3.8 and break later with a misleading ImportError.
case "${CONDA_PREFIX:-}" in
  */.confocal) : ;;
  *) echo "[_hpc_env] FATAL: mamba env not active (CONDA_PREFIX='${CONDA_PREFIX:-unset}')." >&2; return 1 2>/dev/null || exit 1 ;;
esac

# bftools 8.1.1 and the user Fiji copy are installed by env/setup_tools.sh.
export BFTOOLS_DIR="${CONFOCAL_ROOT}/tools/bftools"
export FIJI_DIR="${CONFOCAL_ROOT}/tools/Fiji"
export PATH="${BFTOOLS_DIR}:${PATH}"
# Resolve the package from this file's checkout (main or a worktree), not from CONFOCAL_ROOT.
BENCH_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export BENCH_DIR
export PYTHONPATH="${BENCH_DIR}/src${PYTHONPATH:+:${PYTHONPATH}}"
# bftools defaults to -Xmx512m, too small for a 1024x1024x28x4 uint16 tile read.
export BF_MAX_MEM="${BF_MAX_MEM:-8g}"

[ "${1:-}" = "gpu" ] && module load cuda/12.6 || true
