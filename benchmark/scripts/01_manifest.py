"""Step 1 driver: write tiles_manifest.csv and overlap_check.csv for one section from metadata only.

docs/pilot_benchmark_plan.md §4.1. Runs `showinf -nopix` per tile (no pixel data is read),
keeps each OME-XML under manifest/omexml/, and prints PASS/FAIL for "tile overlap exceeds
the soma diameter". `--limit 1` is the smoke test.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from pilotbench.io import load_config
from pilotbench.manifest import build_records, find_tiles, overlap_check, parse_omp2info, records_to_frame, run_showinf


def bftools_version() -> str:
    """Return the Bio-Formats version bftools reports, to compare with Fiji's 8.1.1.

    Only stdout is read: the JVM prints a "Picked up _JAVA_OPTIONS" notice on stderr.
    """
    out = subprocess.run(["showinf", "-version"], capture_output=True, text=True)
    lines = [ln for ln in out.stdout.splitlines() if "ersion" in ln]
    return " / ".join(lines) or "unknown"


def main() -> int:
    """Parse args, read metadata for the requested tiles, write the manifest and overlap check."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", required=True)
    ap.add_argument("--limit", type=int, default=None, help="only the first N tiles (smoke test: 1)")
    ap.add_argument("--workers", type=int, default=4, help="parallel showinf JVMs")
    args = ap.parse_args()

    cfg = load_config(args.config)
    out = Path(cfg["paths"]["out_dir"]) / "manifest"
    # A --limit (smoke) run writes beside, never over, the full manifest that step 2 reads.
    if args.limit is not None:
        out = out / "smoke"
    tiles = find_tiles(cfg["paths"]["raw_dir"], cfg["section"])[: args.limit]
    if not tiles:
        print("no tiles found", file=sys.stderr)
        return 1
    grids = parse_omp2info(cfg["paths"]["omp2info"])
    print(f"bftools: {bftools_version()} | tiles: {len(tiles)} | omp2info sections: {len(grids)}")

    def one(tile: Path):
        """Read one tile's metadata (one showinf JVM) into manifest records."""
        xml, dump = run_showinf(tile, out / "omexml" / tile.stem)
        return build_records(tile, xml, grids, dump)

    # showinf is a JVM start plus a header read; threads just overlap the subprocesses.
    with ThreadPoolExecutor(args.workers) as pool:
        records = [r for recs in pool.map(one, tiles) for r in recs]
    manifest = records_to_frame(records)
    manifest.to_csv(out / "tiles_manifest.csv", index=False)

    sources = manifest["stage_source"].value_counts().to_dict()
    print(manifest.head(3).T.to_string())
    print(f"stage_source counts: {sources}")
    if any(not str(k).startswith(("ome_plane", "ome_stagelabel")) for k in sources):
        print("WARNING: X/Y stage positions not in OME-XML; using the nominal omp2info grid (plan §4.1 step 3c).")
    print(f"significant_bits: {sorted(manifest['significant_bits'].dropna().unique().tolist())}")

    s = cfg["sizes_um"]
    ov = overlap_check(manifest, s["soma_d95"], s["spec_soma_max"])
    ov.to_csv(out / "overlap_check.csv", index=False)
    if ov.empty or ov["overlap_um"].isna().all():
        print("OVERLAP CHECK: not computable (needs >= 2 neighbouring tiles with stage positions)")
    else:
        mn = ov["overlap_um"].min()
        print(
            f"OVERLAP CHECK: min overlap {mn:.1f} µm ({ov['overlap_px'].min():.0f} px), median "
            f"{ov['overlap_um'].median():.1f} µm, source {ov['stage_source'].mode().iat[0]}\n"
            f"  vs 95th-pct soma {s['soma_d95']} µm: {'PASS' if mn >= s['soma_d95'] else 'FAIL'}\n"
            f"  vs spec max soma {s['spec_soma_max']} µm: {'PASS' if mn >= s['spec_soma_max'] else 'FAIL'}"
        )
    # The nominal grid only restates the metadata's 10% overlap, so the researcher's
    # registration-measured step (fallback d) is judged too; neither is a stage measurement.
    px = float(manifest["dx_um"].iloc[0])
    for step in cfg["overlap"]["measured_step_px"]:
        ov_px = float(manifest["size_x"].iloc[0]) - step
        print(
            f"OVERLAP (researcher's measured step {step} px): {ov_px:.1f} px = {ov_px * px:.1f} µm -> "
            f"vs 95th-pct soma {'PASS' if ov_px * px >= s['soma_d95'] else 'FAIL'}, "
            f"vs spec max {'PASS' if ov_px * px >= s['spec_soma_max'] else 'FAIL'}"
        )
    print(f"wrote {out / 'tiles_manifest.csv'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
