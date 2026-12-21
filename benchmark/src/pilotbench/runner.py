"""Glue shared by the method drivers (03a Fiji, 03b Cellpose) and ground-truth preparation.

Resolves a crop's tile context from the step 1 and step 2 manifests, and turns a method's
raw label volumes into the per-crop output contract of docs/pilot_benchmark_plan.md §5
through the single post-processing path in `linking`.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .crops import CropSpec
from .linking import TileContext, links_table, remove_xy_border
from .io import write_json, write_labels


def crop_context(cfg: dict, crop_id: str, method: str) -> tuple[CropSpec, TileContext, Path]:
    """Return the crop spec, its tile context and the crop image path.

    Stage origin and voxel size come from the step 1 manifest row of the crop's tile, so
    links.csv carries the same provenance (`stage_source`) as the overlap check.
    """
    out = Path(cfg["paths"]["out_dir"])
    spec = next(CropSpec.from_dict(d) for d in cfg["crops"] if str(d["crop_id"]) == crop_id)
    man = pd.read_csv(out / "manifest" / "tiles_manifest.csv").set_index(["tile_id", "series_id"])
    t = man.loc[(spec.tile_id, spec.series_id)]
    ctx = TileContext(
        method=method,
        crop_id=crop_id,
        tile_id=spec.tile_id,
        crop_x0_px=spec.x0,
        crop_y0_px=spec.y0,
        tile_w_px=int(t["size_x"]),
        tile_h_px=int(t["size_y"]),
        dx_um=float(t["dx_um"]),
        dy_um=float(t["dy_um"]),
        dz_um=float(t["dz_um"]),
        x0_um=float(t["stage_x_um"]) if pd.notna(t["stage_x_um"]) else float("nan"),
        y0_um=float(t["stage_y_um"]) if pd.notna(t["stage_y_um"]) else float("nan"),
        z0_um=float(t["stage_z_um"]) if pd.notna(t["stage_z_um"]) else float("nan"),
        stage_source=str(t["stage_source"]),
    )
    return spec, ctx, out / "crops" / crop_id / "image.ome.tiff"


def finalize(raw_soma: np.ndarray, raw_nuc: np.ndarray, ctx: TileContext, out_dir: Path, min_containment: float) -> dict:
    """Apply border removal and linking, then write soma_mask.tif, nuc_mask.tif and links.csv.

    Returns a small summary (object counts before/after border removal, linked pairs) for
    runtime.json, so a smoke test can see at a glance whether anything was segmented.
    """
    soma = remove_xy_border(raw_soma)
    nuc = remove_xy_border(raw_nuc)
    voxel = (ctx.dz_um, ctx.dy_um, ctx.dx_um)
    write_labels(out_dir / "soma_mask.tif", soma, voxel)
    write_labels(out_dir / "nuc_mask.tif", nuc, voxel)
    rows = links_table(soma, nuc, ctx, min_containment)
    pd.DataFrame(rows, columns=_LINK_COLUMNS).to_csv(out_dir / "links.csv", index=False)
    return {
        "n_soma_raw": int(len(np.unique(raw_soma)) - (raw_soma.min() == 0)),
        "n_soma_kept": int(soma.max()),
        "n_nuc_raw": int(len(np.unique(raw_nuc)) - (raw_nuc.min() == 0)),
        "n_nuc_kept": int(nuc.max()),
        "n_linked": int(sum(r["nucleus_id"] > 0 for r in rows)),
    }


def write_runtime(out_dir: Path, payload: dict) -> None:
    """Write runtime.json for one method run on one crop (plan §5)."""
    write_json(out_dir / "runtime.json", payload)


# Fixed column order so an empty crop still produces a well-formed links.csv header.
_LINK_COLUMNS = [
    "method", "crop_id", "tile_id", "soma_id", "nucleus_id", "containment_frac", "n_nuclei_in_soma",
    "soma_cx_um", "soma_cy_um", "soma_cz_um", "nuc_cx_um", "nuc_cy_um", "nuc_cz_um",
    "soma_gx_um", "soma_gy_um", "soma_gz_um", "nuc_gx_um", "nuc_gy_um", "nuc_gz_um",
    "edge_dist_px", "soma_vol_vox", "nuc_vol_vox", "touches_z", "crop_x0_px", "crop_y0_px",
    "X0_um", "Y0_um", "Z0_um", "stage_source", "dx_um", "dy_um", "dz_um",
]
