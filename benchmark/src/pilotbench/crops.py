"""Step 2: extract pilot sub-volumes with bfconvert and measure their intensity range.

Implements docs/pilot_benchmark_plan.md §4.2. Each crop is a 512 x 512 window of one tile
over all 28 planes, cut by Bio-Formats on read (`bfconvert -crop`), so no whole tile is
converted. The intensity table is written before any Fiji threshold is chosen, because the
spec's 12-bit (0–4095) assumption has not been verified on this data.
"""

from __future__ import annotations

import shlex
from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass
class CropSpec:
    """One entry of the `crops:` list in `pilot.yaml`.

    Attributes:
        x0, y0, w, h: crop window in tile pixels. Kept as tile coordinates so that crop
            centroids can be shifted back to tile and stage coordinates (plan §5,
            `crop_x0_px`, `crop_y0_px`).
        bucket: "standard" or "hard" (plan §4.2), fixed before any segmentation is seen.
        split: "tune" or "test"; test crops are not touched until parameters are frozen.
    """

    crop_id: str
    tile_id: str
    series_id: int
    x0: int
    y0: int
    w: int
    h: int
    bucket: str
    split: str

    @classmethod
    def from_dict(cls, d: dict) -> "CropSpec":
        """Build from a YAML mapping, defaulting series 0 and a 512 x 512 window."""
        return cls(
            crop_id=str(d["crop_id"]),
            tile_id=str(d["tile_id"]),
            series_id=int(d.get("series_id", 0)),
            x0=int(d["x0"]),
            y0=int(d["y0"]),
            w=int(d.get("w", 512)),
            h=int(d.get("h", 512)),
            bucket=str(d["bucket"]),
            split=str(d["split"]),
        )


def bfconvert_command(spec: CropSpec, tile_path: Path, out_path: Path, tile_w: int, tile_h: int) -> list[str]:
    """Return the bfconvert argv that writes one crop as OME-TIFF.

    All channels are kept (a 512 x 512 x 28 x 4 uint16 crop is ~59 MB): bfconvert's
    `-channel` takes a single index, and keeping all four avoids a second read of the raw
    tile if C3/C4 are ever needed. Downstream code selects channels by index from config.

    Raises:
        ValueError: if the window leaves the tile, since bfconvert would silently clip it
            and the crop offset in the linking CSV would then be wrong.
    """
    if spec.x0 < 0 or spec.y0 < 0 or spec.x0 + spec.w > tile_w or spec.y0 + spec.h > tile_h:
        raise ValueError(f"{spec.crop_id}: window {spec.x0},{spec.y0},{spec.w},{spec.h} outside {tile_w}x{tile_h}")
    return [
        "bfconvert",
        "-no-upgrade",
        "-overwrite",
        "-series",
        str(spec.series_id),
        "-crop",
        f"{spec.x0},{spec.y0},{spec.w},{spec.h}",
        str(tile_path),
        str(out_path),
    ]


def shell_line(argv: list[str]) -> str:
    """Quote an argv for the generated, human-readable command file."""
    return " ".join(shlex.quote(a) for a in argv)


def intensity_stats(data_zcyx: np.ndarray, crop_id: str, channel_names: list[str]) -> list[dict]:
    """Per-channel intensity summary of one crop (plan §4.2 step 5).

    `highest_bit` is the index of the top set bit of the maximum (11 means the data fit in
    12 bits). `frac_at_max` is the fraction of voxels equal to the channel maximum: a large
    value means saturation, at either the 12-bit or 16-bit ceiling.
    """
    rows = []
    for c in range(data_zcyx.shape[1]):
        ch = data_zcyx[:, c]
        vmax = int(ch.max())
        pct = np.percentile(ch, [0.1, 1, 50, 99, 99.9])
        rows.append(
            {
                "crop_id": crop_id,
                "channel": c,
                "channel_name": channel_names[c] if c < len(channel_names) else "",
                "min": int(ch.min()),
                "p0.1": float(pct[0]),
                "p1": float(pct[1]),
                "p50": float(pct[2]),
                "p99": float(pct[3]),
                "p99.9": float(pct[4]),
                "max": vmax,
                "highest_bit": vmax.bit_length() - 1 if vmax > 0 else -1,
                "frac_at_max": float((ch == vmax).mean()),
                "exceeds_4095": vmax > 4095,
            }
        )
    return rows
