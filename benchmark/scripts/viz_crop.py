"""QC figure: one z-plane of a crop with each method's soma and nucleus outlines, plus a legend.

For looking at results by eye (crop selection, smoke-test review, annotation checks); it
computes no metric. Columns are the raw plane, then one per method (and `ground truth` if it
exists). Row 1 is the PC marker (green) over DAPI (magenta) with soma and nucleus outlines; row 2 is
DAPI alone with nucleus outlines coloured by whether the nucleus is linked to a soma in
that method's links.csv. Outline colours are fixed by role, so one legend fits every
panel; a legend bar at the bottom also carries a scale bar. Writes a PNG with PIL only.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image, ImageDraw, ImageFont
from skimage.segmentation import find_boundaries

from pilotbench.io import load_config, read_labels, read_ome_tiff

# Fixed role colours (RGB), shared by the panels and the legend.
SOMA = (255, 230, 0)          # yellow
NUC_LINKED = (0, 230, 255)    # cyan
NUC_UNLINKED = (255, 120, 0)  # orange
PC_MARKER = (0, 255, 0)       # green image channel
DAPI = (255, 0, 255)          # magenta image channel
SCALE_UM = 20.0


def stretch(plane: np.ndarray, lo_pct: float = 1.0, hi_pct: float = 99.8) -> np.ndarray:
    """Percentile-stretch one uint16 plane to [0, 1] float, for display only.

    The 8-bit conversion happens only for the figure, on a copy; analysis data stay uint16
    (plan §3).
    """
    lo, hi = np.percentile(plane, [lo_pct, hi_pct])
    return np.clip((plane.astype(np.float32) - lo) / max(hi - lo, 1.0), 0, 1)


def composite(pc: np.ndarray, dapi: np.ndarray) -> np.ndarray:
    """(Y, X) PC marker and DAPI planes -> 8-bit RGB with PC green and DAPI magenta."""
    a, b = stretch(pc), stretch(dapi)
    rgb = a[..., None] * np.array(PC_MARKER) + b[..., None] * np.array(DAPI)
    return np.clip(rgb, 0, 255).astype(np.uint8)


def grey(plane: np.ndarray) -> np.ndarray:
    """(Y, X) plane -> 8-bit grey RGB."""
    return np.repeat((stretch(plane) * 255).astype(np.uint8)[..., None], 3, axis=2)


def draw_outlines(rgb: np.ndarray, labels2d: np.ndarray, colour_of: dict[int, tuple[int, int, int]], default: tuple[int, int, int]) -> np.ndarray:
    """Draw each label's inner 2D boundary; `colour_of` maps label id -> colour, else `default`."""
    out = rgb.copy()
    if labels2d.max() == 0:
        return out
    edge = find_boundaries(labels2d, mode="inner")
    ids = labels2d[edge]
    lut = np.tile(np.array(default, np.uint8), (int(labels2d.max()) + 1, 1))
    for k, c in colour_of.items():
        if k <= labels2d.max():
            lut[k] = c
    out[edge] = lut[ids]
    return out


def linked_nuclei(d: Path) -> set[int]:
    """Nucleus ids that links.csv pairs with a soma (empty set if there is no links.csv)."""
    p = d / "links.csv"
    if not p.exists():
        return set()
    df = pd.read_csv(p)
    return set(int(v) for v in df.loc[df["nucleus_id"] > 0, "nucleus_id"])


def legend_bar(width: int, dx_um: float, z: int, nz: int, font: ImageFont.ImageFont,
               show_unlinked: bool = True) -> Image.Image:
    """Legend strip: channel colours, outline colours, scale bar and plane note.

    Args:
        show_unlinked: list the "nucleus with no soma" colour; left out when no panel has
            such a nucleus, so the legend only names colours that appear.
    """
    h = 64
    im = Image.new("RGB", (width, h), "white")
    d = ImageDraw.Draw(im)
    x, y = 12, 10
    items = [
        ("fill", PC_MARKER, "PC marker (ch 1)"),
        ("fill", DAPI, "DAPI (ch 0)"),
        ("line", SOMA, "soma outline"),
        ("line", NUC_LINKED, "nucleus linked to a soma"),
    ]
    if show_unlinked:
        items.append(("line", NUC_UNLINKED, "nucleus with no soma"))
    for kind, col, text in items:
        if kind == "fill":
            d.rectangle([x, y, x + 22, y + 16], fill=col)
        else:
            d.rectangle([x, y, x + 22, y + 16], outline=col, width=3)
        d.text((x + 30, y), text, fill="black", font=font)
        x += 30 + int(d.textlength(text, font=font)) + 28
    # Scale bar in image pixels (panels are shown at full resolution).
    bar_px = int(round(SCALE_UM / dx_um))
    y2 = 40
    d.rectangle([12, y2 + 4, 12 + bar_px, y2 + 10], fill="black")
    d.text((20 + bar_px, y2 - 2), f"{SCALE_UM:g} um", fill="black", font=font)
    note = f"One optical section shown (z-plane {z} of {nz}). Counts in panel titles are for the whole 3D crop."
    d.text((120 + bar_px, y2 - 2), note, fill="black", font=font)
    return im


def main() -> int:
    """Render the QC panel with legend for one crop and z-plane."""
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
    nz = vol.data.shape[0]
    z = nz // 2 if args.z is None else args.z
    pc, dapi = vol.data[z, cfg["channels"]["soma"]], vol.data[z, cfg["channels"]["nucleus"]]
    top_img, bot_img = composite(pc, dapi), grey(dapi)

    cols: list[tuple[str, Path | None]] = [("image", None)]
    titles = args.labels or args.methods
    cols += [(t, root / "results" / m / args.crop) for m, t in zip(args.methods, titles)]
    gt = Path(cfg["paths"]["gt_dir"]) / args.crop
    if (gt / "soma_mask.tif").exists():
        cols.append(("ground truth", gt))

    rows, heads, any_unlinked = [[], []], [], False
    for title, d in cols:
        if d is None:
            rows[0].append(top_img)
            rows[1].append(bot_img)
            heads.append(f"{args.crop}  (raw)")
            continue
        s, n = read_labels(d / "soma_mask.tif"), read_labels(d / "nuc_mask.tif")
        linked = linked_nuclei(d)
        any_unlinked |= bool(set(np.unique(n).tolist()) - {0} - set(linked))
        # Top row: soma outlines, then nucleus outlines on top, so a nucleus found as a dark
        # hole in the PC marker is visible where it was found.
        top = draw_outlines(top_img, s[z], {}, SOMA)
        top = draw_outlines(top, n[z], {k: NUC_LINKED for k in linked}, NUC_UNLINKED)
        rows[0].append(top)
        rows[1].append(draw_outlines(bot_img, n[z], {k: NUC_LINKED for k in linked}, NUC_UNLINKED))
        heads.append(f"{title}: {int(s.max())} somata, {int(n.max())} nuclei, {len(linked)} linked")

    font = ImageFont.load_default(size=16)
    h, w = top_img.shape[:2]
    pad, top, left = 6, 28, 150
    grid_w = left + len(cols) * (w + pad)
    legend = legend_bar(grid_w, vol.dx_um, z, nz, font, show_unlinked=any_unlinked)
    canvas = Image.new("RGB", (grid_w, top + 2 * (h + pad) + legend.height), "white")
    draw = ImageDraw.Draw(canvas)
    for r, row_name in enumerate(("PC marker + DAPI\nsoma + nucleus\noutlines", "DAPI\nnucleus outlines")):
        draw.multiline_text((8, top + r * (h + pad) + h // 2 - 16), row_name, fill="black", font=font)
        for c, tile in enumerate(rows[r]):
            canvas.paste(Image.fromarray(tile), (left + c * (w + pad), top + r * (h + pad)))
    for c, head in enumerate(heads):
        draw.text((left + c * (w + pad), 6), head, fill="black", font=font)
    canvas.paste(legend, (0, top + 2 * (h + pad)))

    out = Path(args.out) if args.out else root / "figures" / f"{args.crop}_z{z}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out)
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
