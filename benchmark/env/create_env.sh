#!/bin/bash
# Build the .confocal mamba env (run once, on a login node: compute nodes may lack internet).
# Mirrors how L2LGWAS_DFE/.flowdfe was made: `mamba create --prefix`, then pip inside it.
# After a successful build, writes the resolved versions to env/environment.lock.yml.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFOCAL_ROOT="${CONFOCAL_ROOT:-/project/rcc/mehta5/Confocal}"
ENV_PREFIX="${CONFOCAL_ROOT}/.confocal"
CACHE="${CONFOCAL_ROOT}/.cache"
export MAMBA_ROOT_PREFIX="${CACHE}/mamba" CONDA_PKGS_DIRS="${CACHE}/conda_pkgs" PIP_CACHE_DIR="${CACHE}/pip"
mkdir -p "${MAMBA_ROOT_PREFIX}" "${CONDA_PKGS_DIRS}" "${PIP_CACHE_DIR}"

module load python/miniforge-25.3.0
eval "$(mamba shell hook --shell bash)"
if [ ! -d "${ENV_PREFIX}/conda-meta" ]; then
  mamba create --prefix "${ENV_PREFIX}" -c conda-forge --override-channels python=3.12 openjdk=21 -y
fi
mamba activate "${ENV_PREFIX}"
python -m pip install -r "${HERE}/requirements.txt"
mamba env export --prefix "${ENV_PREFIX}" > "${HERE}/environment.lock.yml"
python -m pip freeze > "${HERE}/requirements.lock.txt"
python - <<'PY'
import cellpose, torch, sys
print("python", sys.version.split()[0], "| torch", torch.__version__, "| cellpose", cellpose.version)
PY
