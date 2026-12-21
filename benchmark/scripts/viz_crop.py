"""QC figure: one z-plane of a crop with each method's soma and nucleus outlines overlaid.

For looking at results by eye (crop selection, smoke-test review, annotation checks); it
computes no metric. Rows are the soma channel with soma outlines and the nucleus channel
with nucleus outlines; columns are the raw plane, then one column per method (and `gt` if
ground truth exists). Writes a PNG with PIL only, so the pinned env needs no plotting stack.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from skimage.segmentation import find_boundaries

from pilotbench.io import load_config, read_labels, read_ome_tiff


def to_rgb(plane: np.ndarray, lo_pct: float = 1.0, hi_pct: float = 99.8) -> np.ndarray:
    """Percentile-stretch one uint16 plane to 8-bit grey RGB, for display only.

    The 8-bit conversion happens only here, on a copy; analysis data stay uint16
    (plan §3, no rescaling of the data themselves).
    """
    lo, hi = np.percentile(plane, [lo_pct, hi_pct])
    g = np.clip((plane.astype(float) - lo) / max(hi - lo, 1.0), 0, 1)
    return np.repeat((g * 255).astype(np.uint8)[..., None], 3, axis=2)


def overlay(rgb: np.ndarray, labels2d: np.ndarray, seed: int = 0) -> np.ndarray:
    """Draw each label's 2D boundary in its own colour (fixed seed, so colours are stable)."""
    out = rgb.copy()
    n = int(labels2d.max())
    if n == 0:
        return out
    colours = np.random.default_rng(seed).integers(80, 256, (n + 1, 3), dtype=np.uint8)
    colours[np.arange(n + 1), np.random.default_rng(seed + 1).integers(0, 3, n + 1)] = 40  # avoid grey outlines
    edge = find_boundaries(labels2d, mode="inner")
    out[edge] = colours[labels2d[edge]]
    return out


def main() -> int:
    """Render the QC panel for one crop and z-plane."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", required=True)
    ap.add_argument("--crop", required=True)
    ap.add_argument("--z", type=int, default=None, help="z-plane (default: middle)")
    ap.add_argument("--methods", nargs="+", default=None, help="default: fiji and cellpose.model from the config")
    ap.add_argument("--labels", nargs="+", default=None, help="column titles (default: method names)")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    cfg = load_config(args.config)
    args.methods = args.methods or ["fiji", cfg["cellpose"]["model"]]
    root = Path(cfg["paths"]["out_dir"])
    vol = read_ome_tiff(root / "crops" / args.crop / "image.ome.tiff")
    z = vol.data.shape[0] // 2 if args.z is None else args.z
    soma_img = to_rgb(vol.data[z, cfg["channels"]["soma"]])
    nuc_img = to_rgb(vol.data[z, cfg["channels"]["nucleus"]])

    cols = [("image", None)]
    titles = args.labels or args.methods
    for m, t in zip(args.methods, titles):
        cols.append((t, root / "results" / m / args.crop))
    gt = Path(cfg["paths"]["gt_dir"]) / args.crop
    if (gt / "soma_mask.tif").exists():
        cols.append(("ground truth", gt))

    tiles, heads = [[], []], []
    for title, d in cols:
        if d is None:
            tiles[0].append(soma_img)
            tiles[1].append(nuc_img)
            heads.append(f"{title}  z={z}")
            continue
        s, n = read_labels(d / "soma_mask.tif"), read_labels(d / "nuc_mask.tif")
        tiles[0].append(overlay(soma_img, s[z]))
        tiles[1].append(overlay(nuc_img, n[z], seed=7))
        heads.append(f"{title}: {int(s.max())} somata, {int(n.max())} nuclei (whole crop)")

    h, w = soma_img.shape[:2]
    pad, top, left = 6, 22, 110
    canvas = Image.new("RGB", (left + len(cols) * (w + pad), top + 2 * (h + pad)), "white")
    draw = ImageDraw.Draw(canvas)
    for r, row_name in enumerate(("soma channel", "nucleus channel")):
        draw.text((6, top + r * (h + pad) + h // 2), row_name, fill="black")
        for c, tile in enumerate(tiles[r]):
            canvas.paste(Image.fromarray(tile), (left + c * (w + pad), top + r * (h + pad)))
    for c, head in enumerate(heads):
        draw.text((left + c * (w + pad), 5), head, fill="black")

    out = Path(args.out) if args.out else root / "figures" / f"{args.crop}_z{z}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out)
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
