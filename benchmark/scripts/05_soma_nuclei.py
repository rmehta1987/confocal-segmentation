"""Soma-gated nucleus step: find each PC nucleus inside an existing method's soma masks.

Reads results/<method>/<crop>/soma_mask.tif (already through the shared post-processing),
finds the enclosed dark PC-marker region in each soma with `pilotbench.nuclei`, and writes a
complete §5 output set to results/<method>-sgn/<crop>/: the unchanged soma mask, the new
nucleus mask, links.csv, runtime.json (the upstream run's fields plus this step's time and
parameters) and soma_nuclei.csv (one diagnostic row per soma). The same code runs for every
method, so the nucleus step does not favour either segmenter.

Usage:
    python 05_soma_nuclei.py --config pilot.yaml --method cpsam_v2-pc2d_d53 --crop tune_hard_G003_0012
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pandas as pd
from skimage.segmentation import relabel_sequential

from pilotbench.io import load_config, read_labels, read_ome_tiff, write_json, write_labels
from pilotbench.linking import links_table
from pilotbench.nuclei import SomaNucleusParams, nuclei_in_somata
from pilotbench.runner import _LINK_COLUMNS, crop_context


def main() -> int:
    """Run the soma-gated nucleus step for one method and crop."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", required=True)
    ap.add_argument("--method", required=True, help="results/<method> holding the soma masks")
    ap.add_argument("--crop", required=True)
    args = ap.parse_args()

    cfg = load_config(args.config)
    out_root = Path(cfg["paths"]["out_dir"]) / "results"
    src = out_root / args.method / args.crop
    method = f"{args.method}-sgn"
    dst = out_root / method / args.crop
    dst.mkdir(parents=True, exist_ok=True)
    _, ctx, crop_path = crop_context(cfg, args.crop, method)
    params = SomaNucleusParams.from_dict(cfg.get("soma_nuclei"))

    t0 = time.perf_counter()
    vol = read_ome_tiff(crop_path)
    soma = read_labels(src / "soma_mask.tif")
    voxel = (ctx.dz_um, ctx.dy_um, ctx.dx_um)
    nuc_by_soma, diag = nuclei_in_somata(vol.data[:, cfg["channels"]["soma"]], soma, voxel, params)
    # Contract: nucleus ids are 1..N; keep the soma -> nucleus mapping explicitly in links.csv.
    nuc, fw, _ = relabel_sequential(nuc_by_soma)
    links = {
        int(s): {"nucleus_id": int(fw[s]), "containment_frac": 1.0, "n_nuclei_in_soma": 1}
        for s in np.unique(nuc_by_soma) if s > 0
    }
    write_labels(dst / "nuc_mask.tif", nuc.astype(np.uint16), voxel)
    shutil.copy2(src / "soma_mask.tif", dst / "soma_mask.tif")
    rows = links_table(soma, nuc, ctx, cfg["linking"]["min_containment"], links=links)
    for r in rows:
        r["method"] = method
    pd.DataFrame(rows, columns=_LINK_COLUMNS).to_csv(dst / "links.csv", index=False)
    pd.DataFrame(diag).to_csv(dst / "soma_nuclei.csv", index=False)
    step_s = time.perf_counter() - t0

    upstream = json.loads((src / "runtime.json").read_text())
    write_json(dst / "runtime.json", {
        **upstream,
        "method": method,
        "upstream_method": args.method,
        "n_nuc_kept": int(nuc.max()),
        "n_linked": len(links),
        "soma_nuclei_s": round(step_s, 3),
        "wall_clock_s": round(upstream["wall_clock_s"] + step_s, 3),
        "soma_nuclei_params": asdict(params),
        "soma_nuclei_status": pd.Series([d["status"] for d in diag]).value_counts().to_dict(),
    })
    print({"method": method, "crop": args.crop, "somata": int(soma.max()), "nuclei": int(nuc.max()), "step_s": round(step_s, 1),
           "status": pd.Series([d["status"] for d in diag]).value_counts().to_dict()})
    return 0


if __name__ == "__main__":
    sys.exit(main())
