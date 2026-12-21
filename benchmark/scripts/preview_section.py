"""Section preview: per-tile max projections of the soma and nucleus channels, and a mosaic.

For placing pilot crops on the Purkinje-cell layer (docs/pilot_benchmark_plan.md §4.2)
before any crop is segmented. Each tile is converted whole with bfconvert to a temporary
OME-TIFF on scratch, reduced to a uint16 max projection of the two configured channels, and
the temporary file is deleted, so at most `--workers` tiles are on disk at once. The raw
folder is only read; its mtime is checked as in step 2.

Outputs under <out_dir>/previews/<section>/:
    mip/<tile_id>.tif   (2, 1024, 1024) uint16 max projections: [soma channel, nucleus channel].
    mosaic.png          tiles placed on the stitching grid (x_index, y_index) at the
                        researcher's measured step, downsampled, PC marker green and
                        DAPI magenta, each tile labelled with its 4-digit tile number.

The mosaic is for orientation only: positions use the grid indices and a uniform step, not
a registration, so seams can be off by tens of pixels and axis signs are unverified.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import tifffile
from PIL import Image, ImageDraw, ImageFont

from pilotbench.io import load_config, read_ome_tiff


def tile_mip(tile: pd.Series, channels: tuple[int, int], tmp_root: Path, out_path: Path) -> str:
    """Write the (2, Y, X) uint16 max projection of one tile and return a status string.

    Args:
        tile: one row of tiles_manifest.csv (needs `path`, `series_id`, `tile_id`).
        channels: (soma channel, nucleus channel), 0-based.
        tmp_root: scratch directory for the temporary full-tile OME-TIFF.
        out_path: destination TIFF; an existing file is kept (the script is restartable).
    """
    if out_path.exists():
        return f"{tile.tile_id}: exists"
    with tempfile.TemporaryDirectory(dir=tmp_root) as td:
        tmp = Path(td) / "tile.ome.tiff"
        cmd = ["bfconvert", "-no-upgrade", "-overwrite", "-series", str(int(tile.series_id)), str(tile.path), str(tmp)]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            return f"{tile.tile_id}: bfconvert failed rc={r.returncode}: {r.stderr[-400:]}"
        vol = read_ome_tiff(tmp).data  # (Z, C, Y, X)
        mip = np.stack([vol[:, c].max(axis=0) for c in channels]).astype(np.uint16)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tifffile.imwrite(out_path, mip, metadata={"axes": "CYX"})
    return f"{tile.tile_id}: ok"


def to_u8(img: np.ndarray, lo: float, hi: float) -> np.ndarray:
    """Linear contrast stretch of a uint16 image to uint8 between `lo` and `hi` (display only)."""
    return (np.clip((img.astype(np.float32) - lo) / max(hi - lo, 1.0), 0, 1) * 255).astype(np.uint8)


def build_mosaic(tiles: pd.DataFrame, mip_dir: Path, step_xy: tuple[float, float], scale: int, out_png: Path) -> None:
    """Assemble the downsampled two-colour mosaic and label each tile.

    Contrast limits are section-wide percentiles (1st and 99.7th) of each channel, so tiles
    are comparable; per-tile stretching would make empty tiles look like tissue.

    Args:
        step_xy: grid step in full-resolution pixels (x, y).
        scale: integer downsampling factor (block mean).
    """
    mips = {t: tifffile.imread(mip_dir / f"{t}.tif") for t in tiles.tile_id if (mip_dir / f"{t}.tif").exists()}
    sample = np.concatenate([m[:, ::8, ::8].reshape(2, -1) for m in mips.values()], axis=1)
    lims = [np.percentile(sample[c], [1, 99.7]) for c in range(2)]
    tw = 1024 // scale
    sx, sy = step_xy[0] / scale, step_xy[1] / scale
    W = int(sx * tiles.x_index.max() + tw)
    H = int(sy * tiles.y_index.max() + tw)
    canvas = np.zeros((H, W, 3), np.uint8)
    for t in tiles.itertuples():
        if t.tile_id not in mips:
            continue
        m = mips[t.tile_id]
        small = m.reshape(2, tw, scale, tw, scale).mean(axis=(2, 4))
        g = to_u8(small[0], *lims[0])  # PC marker -> green
        mg = to_u8(small[1], *lims[1])  # DAPI -> magenta
        rgb = np.stack([mg, g, mg], axis=-1)
        x0, y0 = int(round(t.x_index * sx)), int(round(t.y_index * sy))
        region = canvas[y0:y0 + tw, x0:x0 + tw]
        np.maximum(region, rgb, out=region)
    img = Image.fromarray(canvas)
    d = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=max(12, tw // 12))
    for t in tiles.itertuples():
        x0, y0 = int(round(t.x_index * sx)), int(round(t.y_index * sy))
        d.text((x0 + 6, y0 + 4), t.tile_id[-4:], fill=(255, 255, 0), font=font)
    img.save(out_png)


def main() -> int:
    """Make per-tile max projections for one section (parallel bfconvert) and the mosaic PNG."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", required=True)
    ap.add_argument("--workers", type=int, default=8, help="parallel bfconvert JVMs")
    ap.add_argument("--scale", type=int, default=4, help="mosaic downsampling factor")
    ap.add_argument("--only", nargs="*", help="tile numbers (e.g. 0050) to process; default all")
    args = ap.parse_args()

    cfg = load_config(args.config)
    out = Path(cfg["paths"]["out_dir"])
    section = cfg["section"]
    tiles = pd.read_csv(out / "manifest" / "tiles_manifest.csv")
    tiles = tiles[tiles.section == section]
    if args.only:
        tiles_sel = tiles[tiles.tile_id.str[-4:].isin(args.only)]
    else:
        tiles_sel = tiles
    root = out / "previews" / section
    mip_dir, tmp_root = root / "mip", root / "_tmp"
    mip_dir.mkdir(parents=True, exist_ok=True)
    tmp_root.mkdir(parents=True, exist_ok=True)
    channels = (cfg["channels"]["soma"], cfg["channels"]["nucleus"])
    raw = Path(cfg["paths"]["raw_dir"])
    mtime0 = raw.stat().st_mtime

    with ThreadPoolExecutor(args.workers) as pool:
        for msg in pool.map(lambda t: tile_mip(t, channels, tmp_root, mip_dir / f"{t.tile_id}.tif"), (r for _, r in tiles_sel.iterrows())):
            print(msg, flush=True)
    shutil.rmtree(tmp_root, ignore_errors=True)
    if raw.stat().st_mtime != mtime0:
        print("raw folder mtime changed during the run", file=sys.stderr)
        return 1

    step = tuple(cfg["overlap"]["measured_step_px"])
    build_mosaic(tiles, mip_dir, step, args.scale, root / "mosaic.png")
    print("mosaic:", root / "mosaic.png", "tiles with MIP:", len(list(mip_dir.glob("*.tif"))), "of", len(tiles))
    return 0


if __name__ == "__main__":
    os.environ.setdefault("BF_MAX_MEM", "4g")
    sys.exit(main())
