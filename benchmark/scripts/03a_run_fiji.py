"""Step 3a driver: run the headless Fiji baseline on one crop and write the §5 output contract.

docs/pilot_benchmark_plan.md §4.3 (3a). Reads the crop with the same Python reader Cellpose
uses, hands Fiji one calibrated uint16 stack per channel, runs 03a_fiji_segment.ijm on the
user Fiji copy (MorphoLibJ installed), then applies the shared post-processing. Wall-clock,
CPU use and peak RSS cover the whole run, including JVM start and I/O.
"""

from __future__ import annotations

import argparse
import os
import re
import signal
import subprocess
import sys
from pathlib import Path

from pilotbench.io import ResourceMonitor, host_info, load_config, read_labels, read_ome_tiff, write_stack
from pilotbench.linking import TileContext
from pilotbench.runner import crop_context, finalize, write_runtime

MACRO = Path(__file__).with_name("03a_fiji_segment.ijm")


def macro_args(cfg: dict, soma_in: Path, nuc_in: Path, out_dir: Path, ctx: TileContext) -> str:
    """Build the `k=v;...` argument string the macro parses.

    Sizes reach the macro in pixels (rolling-ball radius, Gaussian sigma); the z sigma is
    derived inside the macro from `aniso`. Volume limits are not passed: they are applied
    in Python to every method alike.
    """
    f = cfg["fiji"]
    kv = {"soma_in": soma_in, "nuc_in": nuc_in, "outdir": out_dir, "aniso": ctx.dz_um / ctx.dx_um}
    for p, key in (("s", "soma"), ("n", "nucleus")):
        g = f[key]
        open_um = float(g.get("open_um", 0.0))
        kv.update({
            f"{p}_rb": g["rolling_ball_px"], f"{p}_sig": g["gauss_sigma_xy"], f"{p}_thr": g["threshold"], f"{p}_dyn": g["watershed_dynamic"],
            # Opening ball radius in voxels, from µm, per axis (voxels are anisotropic).
            f"{p}_oxy": round(open_um / ctx.dx_um), f"{p}_oz": round(open_um / ctx.dz_um),
        })
    return ";".join(f"{k}={v}" for k, v in kv.items())


def run_fiji(cmd: list[str], timeout_s: int) -> tuple[int | None, str, str]:
    """Run Fiji in its own session; on timeout kill the whole process group.

    The launcher may fork the JVM rather than exec it, so killing only the launcher could
    leave the JVM holding the job until the Slurm limit (it hung 55 min once). Returns
    (returncode or None on timeout, stdout, stderr); output is kept even on timeout.
    """
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True, env=os.environ.copy())
    try:
        out, err = proc.communicate(timeout=timeout_s)
        return proc.returncode, out, err
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        out, err = proc.communicate()
        return None, out, err + f"\n[03a_run_fiji] killed after {timeout_s} s timeout"


def main() -> int:
    """Run Fiji on one crop, post-process, and write masks, links.csv and runtime.json."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", required=True)
    ap.add_argument("--crop", required=True)
    ap.add_argument("--variant", default="base", help="key of fiji.variants in the config (default: base)")
    args = ap.parse_args()

    cfg = load_config(args.config)
    variants = cfg["fiji"].get("variants", {"base": {}})
    if args.variant not in variants:
        ap.error(f"unknown variant {args.variant!r}; config has {sorted(variants)}")
    # A variant overrides keys of fiji.soma only; nuclei come from the shared nucleus step.
    cfg["fiji"]["soma"].update(variants[args.variant])
    method = "fiji" if args.variant == "base" else f"fiji-{args.variant}"
    spec, ctx, crop_path = crop_context(cfg, args.crop, "fiji")
    out_dir = Path(cfg["paths"]["out_dir"]) / "results" / method / args.crop
    out_dir.mkdir(parents=True, exist_ok=True)
    # Stale outputs from an earlier run must not pass for this run's results.
    for name in ("raw_soma.tif", "raw_nuc.tif", "soma_mask.tif", "nuc_mask.tif", "links.csv", "runtime.json"):
        (out_dir / name).unlink(missing_ok=True)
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
        rc, out, err = run_fiji(cmd, cfg["fiji"]["timeout_s"])
        (out_dir / "fiji.log").write_text(out + "\n--- stderr ---\n" + err)
        # The legacy launcher can exit 0 after a macro error, so require the macro's own marker.
        ok = rc is not None and "FIJI_DONE" in out and (out_dir / "raw_soma.tif").exists() and (out_dir / "raw_nuc.tif").exists()
        if not ok:
            print(f"Fiji failed (rc={rc}); see {out_dir / 'fiji.log'}", file=sys.stderr)
            print(out[-3000:], err[-3000:], file=sys.stderr)
            return 1
        summary = finalize(read_labels(out_dir / "raw_soma.tif"), read_labels(out_dir / "raw_nuc.tif"), ctx, out_dir, cfg)
    ij = re.search(r"IJ_VERSION (\S+)", out)
    write_runtime(out_dir, {
        "method": method, "variant": args.variant, "crop_id": args.crop, **mon.result, **host_info(), **summary,
        "fiji_version": ij.group(1) if ij else None, "plugins": _plugin_versions(fiji.parent),
        "params": cfg["fiji"], "fiji_dir": str(fiji.parent),
    })
    print({**mon.result, **{k: v for k, v in summary.items() if k.startswith("n_")}})
    return 0


def _plugin_versions(fiji_dir: Path) -> list[str]:
    """Jar names of MorphoLibJ, the 3D Suite and Bio-Formats in the Fiji copy (versions are in the names)."""
    pats = ("MorphoLibJ", "mcib3d", "formats-api")
    return sorted(p.name for p in fiji_dir.rglob("*.jar") if any(s in p.name for s in pats))


if __name__ == "__main__":
    sys.exit(main())
