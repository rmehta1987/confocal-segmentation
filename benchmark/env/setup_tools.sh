#!/bin/bash
# Install the two non-Python tools the pilot needs, under $CONFOCAL_ROOT/tools (git-ignored):
#   1. bftools 8.1.1 (showinf/bfconvert) -- same Bio-Formats version as the shared Fiji module,
#      so the manifest and the crops are read by the reader Fiji was verified with
#      (docs/pilot_benchmark_plan.md §8, "bftools ... different Bio-Formats" risk).
#   2. A user copy of the shared Fiji with MorphoLibJ (IJPB-plugins) and the 3D ImageJ Suite
#      enabled; the shared module has neither (plan §6.3).
# Run on a login node (needs internet). Idempotent: skips finished parts.
set -euo pipefail
CONFOCAL_ROOT="${CONFOCAL_ROOT:-/project/rcc/mehta5/Confocal}"
TOOLS="${CONFOCAL_ROOT}/tools"
BF_VERSION=8.1.1
SHARED_FIJI=/software/fiji-20260307-1417-el8-x86_64
mkdir -p "${TOOLS}"

if [ ! -x "${TOOLS}/bftools/showinf" ]; then
  tmp="$(mktemp -d "${TOOLS}/.bftools.XXXX")"
  # downloads.openmicroscopy.org is unreachable from Midway3 (timed out, 2026-12-21);
  # the GitHub release carries the same bftools.zip.
  curl -fsSL -o "${tmp}/bftools.zip" "https://github.com/ome/bioformats/releases/download/v${BF_VERSION}/bftools.zip"
  (cd "${tmp}" && unzip -q bftools.zip)
  mv "${tmp}/bftools" "${TOOLS}/bftools" && rm -rf "${tmp}"
fi
echo "bftools: $(ls "${TOOLS}/bftools"/*.jar | xargs -n1 basename | tr '\n' ' ')"

if [ ! -d "${TOOLS}/Fiji" ]; then
  # Copy, not symlink: the updater writes into the installation.
  cp -a "${SHARED_FIJI}" "${TOOLS}/Fiji.partial" && mv "${TOOLS}/Fiji.partial" "${TOOLS}/Fiji"
fi
cd "${TOOLS}/Fiji"
# The new fiji-linux-x64 launcher needs glibc 2.34 (EL8 has 2.28); the module itself
# launches ImageJ-linux64, so the copy does too.
LAUNCHER=./ImageJ-linux64
# Keep the JVM's user files (~/.imagej, ~/.java) out of the nearly full home directory.
export _JAVA_OPTIONS="-Duser.home=${CONFOCAL_ROOT}/.cache/java_home"
"${LAUNCHER}" --headless --update add-update-site "IJPB-plugins" "https://sites.imagej.net/IJPB-plugins/"
"${LAUNCHER}" --headless --update add-update-site "3D ImageJ Suite" "https://sites.imagej.net/Tboudier/"
"${LAUNCHER}" --headless --update update
echo "Installed plugin jars:"
ls jars plugins | grep -iE 'MorphoLibJ|mcib3d|3D_ImageJ_Suite|imagescience' || { echo "FATAL: plugins missing" >&2; exit 1; }
