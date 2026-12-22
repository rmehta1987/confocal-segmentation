"""Report figure: one optical section of a crop, a few methods side by side, easy to read.

Unlike viz_crop.py (a QC sheet with every method and a DAPI-only row), this draws a small
grid of large panels for a written report: the raw composite, then one panel per method with
soma (yellow) and nucleus (cyan) outlines drawn thick, with a dark edge so they stay visible
on the green PC marker. Panels are enlarged by an integer factor before outlines are drawn,
so lines stay crisp. Writes a PNG with PIL only.

Usage:
    python fig_report_crop.py --config benchmark/config/pilot.yaml --crop tune_hard_G003_0012 \
        --z 9 --methods fiji-sgn cpsam_v2-pc2d_d53-sgn --labels "Fiji" "Cellpose, PC only" \
        --out fig2.png
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as ndi
from skimage.segmentation import find_boundaries

from pilotbench.io import load_config, read_labels, read_ome_tiff

SOMA = (255, 230, 0)        # yellow
NUCLEUS = (0, 230, 255)     # cyan
EDGE = (0, 0, 0)            # dark edge under every outline
PC_MARKER = (0, 255, 0)     # green image channel
DAPI = (255, 0, 255)        # magenta image channel
SCALE_UM = 20.0
# PIL's built-in font has no "µ"; use a system TrueType font when one is present.
FONT_FILES = ("/usr/share/fonts/dejavu/DejaVuSans.ttf", "/usr/share/fonts/dejavu/DejaVuSansMono.ttf")


def load_font(size: int) -> ImageFont.ImageFont:
    """DejaVu Sans at `size` px if installed (it has "µ"), else PIL's built-in font."""
    for f in FONT_FILES:
        if Path(f).exists():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default(size=size)


def stretch(plane: np.ndarray, lo_pct: float = 1.0, hi_pct: float = 99.8) -> np.ndarray:
    """Percentile-stretch one uint16 plane to [0, 1] float, for display only (data stay uint16)."""
    lo, hi = np.percentile(plane, [lo_pct, hi_pct])
    return np.clip((plane.astype(np.float32) - lo) / max(hi - lo, 1.0), 0, 1)


def composite(pc: np.ndarray, dapi: np.ndarray) -> np.ndarray:
    """(Y, X) PC marker and DAPI planes -> 8-bit RGB with PC green and DAPI magenta."""
    a, b = stretch(pc), stretch(dapi)
    rgb = a[..., None] * np.array(PC_MARKER) + b[..., None] * np.array(DAPI)
    return np.clip(rgb, 0, 255).astype(np.uint8)


def enlarge(a: np.ndarray, k: int) -> np.ndarray:
    """Nearest-neighbour enlargement of a 2D or (Y, X, C) array by integer factor k."""
    return np.repeat(np.repeat(a, k, axis=0), k, axis=1)


def draw_thick(rgb: np.ndarray, labels2d: np.ndarray, colour: tuple[int, int, int], width: int) -> np.ndarray:
    """Draw every label's boundary `width` px thick in `colour`, over a 1-px-wider dark edge."""
    if labels2d.max() == 0:
        return rgb
    edge = find_boundaries(labels2d, mode="inner")
    line = ndi.binary_dilation(edge, iterations=max(width // 2, 1))
    halo = ndi.binary_dilation(line, iterations=1)
    out = rgb.copy()
    out[halo] = EDGE
    out[line] = colour
    return out


def main() -> int:
    """Render the report figure for one crop and optical section."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", required=True)
    ap.add_argument("--crop", required=True)
    ap.add_argument("--z", type=int, required=True, help="optical section to show")
    ap.add_argument("--methods", nargs="+", required=True, help="result folder names under results/")
    ap.add_argument("--labels", nargs="+", required=True, help="panel titles, one per method")
    ap.add_argument("--ncols", type=int, default=2)
    ap.add_argument("--scale", type=int, default=2, help="integer enlargement of each panel")
    ap.add_argument("--line", type=int, default=5, help="outline width in enlarged pixels")
    ap.add_argument("--font", type=int, default=40)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    if len(args.labels) != len(args.methods):
        ap.error("--labels needs one title per method")

    cfg = load_config(args.config)
    root = Path(cfg["paths"]["out_dir"])
    vol = read_ome_tiff(root / "crops" / args.crop / "image.ome.tiff")
    z, k = args.z, args.scale
    base = enlarge(composite(vol.data[z, cfg["channels"]["soma"]], vol.data[z, cfg["channels"]["nucleus"]]), k)

    panels = [("Image", "PC marker (green), DAPI (magenta)", base)]
    for m, title in zip(args.methods, args.labels):
        d = root / "results" / m / args.crop
        s, n = read_labels(d / "soma_mask.tif"), read_labels(d / "nuc_mask.tif")
        img = draw_thick(base, enlarge(s[z], k), SOMA, args.line)
        img = draw_thick(img, enlarge(n[z], k), NUCLEUS, args.line)
        panels.append((title, f"{int(s.max())} somata, {int(n.max())} with a nucleus (whole 3D crop)", img))

    font = load_font(args.font)
    small = load_font(int(args.font * 0.8))
    h, w = base.shape[:2]
    gap, head = 24, int(args.font * 2.6)
    ncols = args.ncols
    nrows = -(-len(panels) // ncols)
    legend_h = int(args.font * 2.2)
    W = ncols * w + (ncols + 1) * gap
    H = nrows * (head + h + gap) + gap + legend_h
    canvas = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(canvas)
    for i, (title, sub, img) in enumerate(panels):
        r, c = divmod(i, ncols)
        x = gap + c * (w + gap)
        y = gap + r * (head + h + gap)
        d.text((x, y), f"{chr(ord('a') + i)}  {title}", fill="black", font=font)
        d.text((x, y + int(args.font * 1.25)), sub, fill=(70, 70, 70), font=small)
        canvas.paste(Image.fromarray(img), (x, y + head))

    # Legend and scale bar along the bottom.
    y = H - legend_h + int(args.font * 0.4)
    x = gap
    for col, text in ((SOMA, "soma outline"), (NUCLEUS, "nucleus outline")):
        d.rectangle([x, y, x + args.font, y + args.font], fill=EDGE)
        d.rectangle([x + 4, y + 4, x + args.font - 4, y + args.font - 4], fill=col)
        d.text((x + args.font + 12, y - 2), text, fill="black", font=font)
        x += args.font + 12 + int(d.textlength(text, font=font)) + 50
    bar = int(round(SCALE_UM / vol.dx_um * k))
    d.rectangle([x, y + args.font // 2 - 5, x + bar, y + args.font // 2 + 5], fill="black")
    d.text((x + bar + 14, y - 2), f"{SCALE_UM:g} µm", fill="black", font=font)
    x += bar + 14 + int(d.textlength(f"{SCALE_UM:g} µm", font=font)) + 50
    d.text((x, y - 2), f"optical section {z} of {vol.data.shape[0]}", fill=(70, 70, 70), font=font)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out)
    print(out, canvas.size)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
