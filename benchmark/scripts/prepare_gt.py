"""Turn one crop's raw annotations into scorable ground truth under paths.gt_dir/<crop_id>/.

docs/pilot_benchmark_plan.md §7 (annotation) and §5 (contract). The annotator delivers 3D
label TIFFs (Z, Y, X) for somata and nuclei, and ideally a CSV of their links. This applies
the same X/Y border rule as every method and keeps only nuclei linked to a kept soma
(pilotbench.runner.prepare_gt), so 04_evaluate.py can score the crop without guaranteed
false negatives. Ground truth lives on /project, because scratch is purged.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from pilotbench.io import load_config, read_labels
from pilotbench.runner import crop_context, prepare_gt


def main() -> int:
    """Prepare ground truth for one crop and print what was kept."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", required=True)
    ap.add_argument("--crop", required=True)
    ap.add_argument("--soma", required=True, help="annotated soma label TIFF (Z, Y, X)")
    ap.add_argument("--nuc", required=True, help="annotated nucleus label TIFF (Z, Y, X)")
    ap.add_argument("--links", help="CSV with soma_id,nucleus_id in annotation ids (else derived by containment)")
    args = ap.parse_args()

    cfg = load_config(args.config)
    _, ctx, _ = crop_context(cfg, args.crop, "gt")
    soma, nuc = read_labels(args.soma), read_labels(args.nuc)
    links = None
    if args.links:
        df = pd.read_csv(args.links)
        links = dict(zip(df["soma_id"].astype(int), df["nucleus_id"].fillna(0).astype(int)))
    out = Path(cfg["paths"]["gt_dir"]) / args.crop
    out.mkdir(parents=True, exist_ok=True)
    print(prepare_gt(soma, nuc, ctx, out, cfg, links))
    return 0


if __name__ == "__main__":
    sys.exit(main())
