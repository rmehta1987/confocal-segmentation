"""Step 3a driver: run the headless Fiji baseline on one crop and write the §5 output contract.

docs/pilot_benchmark_plan.md §4.3 (3a). Launches the user Fiji copy (MorphoLibJ installed)
on 03a_fiji_segment.ijm, which writes raw label images; then applies the shared border
removal and linking. Wall-clock and peak RSS cover the whole run including the JVM and I/O.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

from pilotbench.io import ResourceMonitor, host_info, load_config, read_labels, read_ome_tiff, write_stack
from pilotbench.runner import crop_context, finalize, write_runtime

MACRO = Path(__file__).with_name("03a_fiji_segment.ijm")


def macro_args(cfg: dict, soma_in: Path, nuc_in: Path, out_dir: Path, ctx) -> str:
    """Build the `k=v;...` argument string the macro parses."""
    f = cfg["fiji"]
    kv = {
        "soma_in": soma_in,
        "nuc_in": nuc_in,
        "outdir": out_dir,
        "aniso": ctx.dz_um / ctx.dx_um,
        "dx": ctx.dx_um,
        "dz": ctx.dz_um,
    }
    for p, key in (("s", "soma"), ("n", "nucleus")):
        g = f[key]
        kv.update({
            f"{p}_rb": g["rolling_ball_px"], f"{p}_sig": g["gauss_sigma_xy"], f"{p}_thr": g["threshold"],
            f"{p}_dyn": g["watershed_dynamic"], f"{p}_min": g["min_vol_um3"], f"{p}_max": g["max_vol_um3"],
        })
    return ";".join(f"{k}={v}" for k, v in kv.items())


def main() -> int:
    """Run Fiji on one crop, post-process, and write masks, links.csv and runtime.json."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", required=True)
    ap.add_argument("--crop", required=True)
    args = ap.parse_args()

    cfg = load_config(args.config)
    spec, ctx, crop_path = crop_context(cfg, args.crop, "fiji")
    out_dir = Path(cfg["paths"]["out_dir"]) / "results" / "fiji" / args.crop
    out_dir.mkdir(parents=True, exist_ok=True)
    fiji = Path(cfg["paths"]["fiji_dir"]) / "ImageJ-linux64"
    soma_in, nuc_in = out_dir / "fiji_in_soma.tif", out_dir / "fiji_in_nuc.tif"
    cmd = [
        str(fiji), "--headless", "--console", f"--mem={cfg['fiji']['heap_gb']}g",
        "-macro", str(MACRO), macro_args(cfg, soma_in, nuc_in, out_dir, ctx),
    ]
    with ResourceMonitor() as mon:
        # Same reader as Cellpose, inside the timed block, so both methods pay the same I/O.
        vol = read_ome_tiff(crop_path)
        voxel = (ctx.dz_um, ctx.dy_um, ctx.dx_um)
        write_stack(soma_in, vol.data[:, cfg["channels"]["soma"]], voxel)
        write_stack(nuc_in, vol.data[:, cfg["channels"]["nucleus"]], voxel)
        # Timeout guards against a JVM that never exits after the macro (seen on Midway3).
        proc = subprocess.run(cmd, capture_output=True, text=True, env=os.environ.copy(), timeout=cfg["fiji"]["timeout_s"])
        (out_dir / "fiji.log").write_text(proc.stdout + "\n--- stderr ---\n" + proc.stderr)
        # The legacy launcher can exit 0 after a macro error, so require the macro's own marker.
        if "FIJI_DONE" not in proc.stdout or not (out_dir / "raw_soma.tif").exists():
            print(f"Fiji failed; see {out_dir / 'fiji.log'}", file=sys.stderr)
            print(proc.stdout[-3000:], proc.stderr[-3000:], file=sys.stderr)
            return 1
        summary = finalize(
            read_labels(out_dir / "raw_soma.tif"), read_labels(out_dir / "raw_nuc.tif"),
            ctx, out_dir, cfg["linking"]["min_containment"],
        )
    write_runtime(out_dir, {
        "method": "fiji", "crop_id": args.crop, **mon.result, **host_info(), **summary,
        "fiji_threads": int(os.environ.get("SLURM_CPUS_PER_TASK", os.cpu_count() or 1)),
        "params": cfg["fiji"], "fiji_dir": str(fiji.parent),
    })
    print({**mon.result, **summary})
    return 0


if __name__ == "__main__":
    sys.exit(main())
