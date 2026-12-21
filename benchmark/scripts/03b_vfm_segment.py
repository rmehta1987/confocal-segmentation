"""Step 3b driver: Cellpose-SAM (cpsam) zero-shot 3D segmentation of one crop on one RTX 6000.

docs/pilot_benchmark_plan.md §4.3 (3b). Two model runs per crop: somata from
[PC marker, DAPI] and nuclei from DAPI alone, both `do_3D=True` with anisotropy dz/dx and
`use_bfloat16=False` (Turing has no native bf16). Raw labels then go through the same
border removal and linking as Fiji and the ground truth. The runtime projection uses a
crop entry named `fulltile` (window 0,0,1024,1024, split `timing`), run once parameters
are frozen; `--check-only` just proves CUDA, weights and the API work.
"""

from __future__ import annotations

import argparse
import inspect
import os
import sys
import time
from pathlib import Path

import numpy as np

from pilotbench.io import ResourceMonitor, host_info, load_config, read_ome_tiff
from pilotbench.runner import crop_context, finalize, write_runtime


def gpu_report() -> dict:
    """Describe the visible GPU and the torch build, failing if CUDA or sm_75 is unavailable.

    cu126 wheels are expected to include Turing (sm_75); this is the runtime proof the
    plan's §6.2 asks for rather than an assumption.
    """
    import torch

    if not torch.cuda.is_available():
        raise RuntimeError("torch.cuda.is_available() is False")
    arch = torch.cuda.get_arch_list()
    cap = torch.cuda.get_device_capability(0)
    if f"sm_{cap[0]}{cap[1]}" not in arch:
        raise RuntimeError(f"torch {torch.__version__} lacks kernels for sm_{cap[0]}{cap[1]}: {arch}")
    return {
        "torch": torch.__version__,
        "torch_cuda": torch.version.cuda,
        "gpu_name": torch.cuda.get_device_name(0),
        "compute_capability": f"{cap[0]}.{cap[1]}",
        "arch_list": arch,
        "vram_total_gb": round(torch.cuda.get_device_properties(0).total_memory / 1e9, 2),
    }


def load_model(cfg: dict):
    """Build the Cellpose model with bf16 disabled; errors if this Cellpose lacks the flag.

    Checking the signature turns a silently ignored keyword (and an unrecorded bf16 run on
    a Turing card) into a hard failure.
    """
    from cellpose import models

    c = cfg["cellpose"]
    params = inspect.signature(models.CellposeModel.__init__).parameters
    if "use_bfloat16" not in params:
        raise RuntimeError("installed Cellpose has no use_bfloat16 argument; cannot honour the Turing constraint")
    return models.CellposeModel(gpu=True, pretrained_model=c["model"], use_bfloat16=c["use_bfloat16"])


def run_eval(model, img: np.ndarray, channel_axis: int | None, diameter_px: float | None, aniso: float, cfg: dict) -> tuple[np.ndarray, dict]:
    """Run one Cellpose evaluation (3D, or 2D + stitch) and return (labels, the exact kwargs passed).

    Shapes: `img` is (Z, C, Y, X) with `channel_axis=1`, or (Z, Y, X) with
    `channel_axis=None`; uint16 is passed unchanged and Cellpose's own percentile
    normalisation applies (no 8-bit rescale, plan §3).
    """
    c = cfg["cellpose"]
    kw = {
        "z_axis": 0,
        "channel_axis": channel_axis,
        "do_3D": c["do_3D"],
        "stitch_threshold": c["stitch_threshold"],
        "anisotropy": aniso,
        "diameter": diameter_px if c["pass_diameter"] else None,
        "batch_size": c["batch_size"],
        "cellprob_threshold": c["cellprob_threshold"],
    }
    # Cellpose 4.2.1.1 documents flow_threshold as "not used for 3D"; passing it would
    # record a filter in runtime.json that was never applied.
    if not c["do_3D"]:
        kw["flow_threshold"] = c["flow_threshold"]
    allowed = inspect.signature(model.eval).parameters
    unknown = set(kw) - set(allowed)
    if unknown:
        raise RuntimeError(f"CellposeModel.eval lacks {sorted(unknown)}")
    masks = model.eval(img, **kw)[0]
    return np.asarray(masks), kw


def main() -> int:
    """Segment one crop (or a full tile) with cpsam and write the §5 output contract."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", required=True)
    ap.add_argument("--crop", help="crop_id from pilot.yaml")
    ap.add_argument("--check-only", action="store_true", help="CUDA + weights + API check, no image")
    ap.add_argument("--variant", default="base", help="key of cellpose.variants in the config (default: base)")
    args = ap.parse_args()
    cfg = load_config(args.config)
    variants = cfg["cellpose"]["variants"]
    if args.variant not in variants:
        ap.error(f"unknown variant {args.variant!r}; config has {sorted(variants)}")
    cfg["cellpose"].update(variants[args.variant])
    # Results are keyed by model and variant, so runs of different settings never overwrite
    # each other (the cpsam_v2 smoke once replaced the cpsam v1 masks).
    method = cfg["cellpose"]["model"] + ("" if args.variant == "base" else f"-{args.variant}")

    import cellpose

    info = {"cellpose": getattr(cellpose, "version", "unknown"), **gpu_report()}
    print(info)
    if args.check_only:
        model = load_model(cfg)
        # Tiny random volume: proves the 3D path runs on this GPU without touching data.
        rnd = np.random.default_rng(0).integers(0, 4096, (8, 2, 128, 128), dtype=np.uint16)
        run_eval(model, rnd, 1, None, 1.45, cfg)
        print("CHECK_OK", {"weights_dir": os.environ.get("CELLPOSE_LOCAL_MODELS_PATH")})
        return 0
    if not args.crop:
        ap.error("--crop is required unless --check-only")

    spec, ctx, crop_path = crop_context(cfg, args.crop, method)
    out_dir = Path(cfg["paths"]["out_dir"]) / "results" / method / args.crop
    out_dir.mkdir(parents=True, exist_ok=True)
    ch_s, ch_n = cfg["channels"]["soma"], cfg["channels"]["nucleus"]
    aniso = ctx.dz_um / ctx.dx_um
    d = cfg["sizes_um"]
    with ResourceMonitor(gpu_index=0) as mon:
        # Model load is inside the timed block, as JVM start is for Fiji; it is also timed
        # on its own so a projection can treat it as a once-per-job cost.
        t0 = time.perf_counter()
        model = load_model(cfg)
        model_load_s = time.perf_counter() - t0
        vol = read_ome_tiff(crop_path)
        # Somata: PC marker first, DAPI second; cpsam is trained to be channel-order
        # invariant, and whether DAPI helps is checked on tuning crops (plan §4.3).
        role = {"soma": ch_s, "nucleus": ch_n}
        soma_ch = [role[r] for r in cfg["cellpose"]["soma_inputs"]]
        soma_img = vol.data[:, soma_ch] if len(soma_ch) > 1 else vol.data[:, soma_ch[0]]
        soma, kw_s = run_eval(model, soma_img, 1 if len(soma_ch) > 1 else None, d["soma_d_median"] / ctx.dx_um, aniso, cfg)
        nuc, kw_n = run_eval(model, vol.data[:, ch_n], None, d["nucleus_d"] / ctx.dx_um, aniso, cfg)
        summary = finalize(soma, nuc, ctx, out_dir, cfg)
    write_runtime(out_dir, {
        "method": method, "variant": args.variant, "soma_inputs": cfg["cellpose"]["soma_inputs"], "crop_id": args.crop, **mon.result, **host_info(), **info, **summary,
        "eval_kwargs_soma": kw_s, "eval_kwargs_nuc": kw_n, "use_bfloat16": cfg["cellpose"]["use_bfloat16"],
        "model": cfg["cellpose"]["model"], "model_load_s": round(model_load_s, 3), "gpus_used": 1,
    })
    print({**mon.result, **{k: v for k, v in summary.items() if k.startswith("n_")}})
    return 0


if __name__ == "__main__":
    sys.exit(main())
