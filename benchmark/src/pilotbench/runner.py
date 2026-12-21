"""Glue shared by the method drivers (03a Fiji, 03b Cellpose) and ground-truth preparation.

Resolves a crop's tile context from the step 1 and step 2 manifests, and turns raw label
volumes into the per-crop output contract of docs/pilot_benchmark_plan.md §5 through the
single post-processing path in `linking`: `finalize` for method output, `prepare_gt` for
annotations.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from skimage.segmentation import relabel_sequential

from .crops import CropSpec
from .linking import TileContext, filter_volume, link_nuclei, links_table, remove_xy_border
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


def finalize(raw_soma: np.ndarray, raw_nuc: np.ndarray, ctx: TileContext, out_dir: Path, cfg: dict) -> dict:
    """Shared post-processing of one method's raw labels; writes soma_mask.tif, nuc_mask.tif, links.csv.

    Order: volume filter (config `postproc`, same limits for every method), then X/Y border
    removal, then containment linking. Returns object counts at each stage for runtime.json,
    so a smoke test shows at a glance whether anything was segmented.
    """
    vox = ctx.dx_um * ctx.dy_um * ctx.dz_um
    pp = cfg["postproc"]
    soma_f = filter_volume(raw_soma, vox, *pp["soma_vol_um3"])
    nuc_f = filter_volume(raw_nuc, vox, *pp["nuc_vol_um3"])
    soma = remove_xy_border(soma_f)
    nuc = remove_xy_border(nuc_f)
    min_containment = cfg["linking"]["min_containment"]
    voxel = (ctx.dz_um, ctx.dy_um, ctx.dx_um)
    write_labels(out_dir / "soma_mask.tif", soma, voxel)
    write_labels(out_dir / "nuc_mask.tif", nuc, voxel)
    rows = links_table(soma, nuc, ctx, min_containment)
    pd.DataFrame(rows, columns=_LINK_COLUMNS).to_csv(out_dir / "links.csv", index=False)
    return {
        "n_soma_raw": _count(raw_soma),
        "n_soma_after_volume": int(soma_f.max()),
        "n_soma_kept": int(soma.max()),
        "n_nuc_raw": _count(raw_nuc),
        "n_nuc_after_volume": int(nuc_f.max()),
        "n_nuc_kept": int(nuc.max()),
        "n_linked": int(sum(r["nucleus_id"] > 0 for r in rows)),
        "postproc": pp,
        "min_containment": min_containment,
        "channels": cfg["channels"],
    }


def _count(labels: np.ndarray) -> int:
    """Number of distinct non-zero labels (raw outputs may have gaps in their ids)."""
    u = np.unique(labels)
    return int((u > 0).sum())


def prepare_gt(
    raw_soma: np.ndarray, raw_nuc: np.ndarray, ctx: TileContext, out_dir: Path, cfg: dict,
    annot_links: dict[int, int] | None = None,
) -> dict:
    """Turn an annotator's masks into scorable ground truth in the §5 contract.

    Removes X/Y border-touching somata (as for every method), then keeps only nuclei linked
    to a surviving soma, so a nucleus whose soma was removed at the border cannot become a
    false negative that no method can match (the nucleus score is gated by GT somata).
    No volume filter: annotations are the truth, not a candidate set.

    Args:
        annot_links: annotator's soma_id -> nucleus_id in the raw annotation ids. If None,
            links are derived by the same containment rule as the methods, which only
            makes sense when the annotator drew nuclei inside somata.
    """
    touching = np.unique(np.concatenate([raw_soma[:, [0, -1], :].ravel(), raw_soma[:, :, [0, -1]].ravel()]))
    soma_kept = np.where(np.isin(raw_soma, touching[touching > 0]), 0, raw_soma)
    soma, fw_s, _ = relabel_sequential(soma_kept)
    if annot_links is None:
        derived = link_nuclei(soma_kept, raw_nuc, cfg["linking"]["min_containment"])
        annot_links = {s: v["nucleus_id"] for s, v in derived.items()}
    kept = set(np.unique(soma_kept).tolist()) - {0}
    pairs = {int(fw_s[s]): int(n) for s, n in annot_links.items() if n and s in kept}
    nuc_keep = np.where(np.isin(raw_nuc, list(pairs.values())), raw_nuc, 0)
    nuc, fw_n, _ = relabel_sequential(nuc_keep)
    links = {s: {"nucleus_id": int(fw_n[n]), "containment_frac": float("nan"), "n_nuclei_in_soma": 1} for s, n in pairs.items()}
    write_labels(out_dir / "soma_mask.tif", soma, (ctx.dz_um, ctx.dy_um, ctx.dx_um))
    write_labels(out_dir / "nuc_mask.tif", nuc, (ctx.dz_um, ctx.dy_um, ctx.dx_um))
    rows = links_table(soma, nuc, ctx, cfg["linking"]["min_containment"], links=links)
    pd.DataFrame(rows, columns=_LINK_COLUMNS).to_csv(out_dir / "links.csv", index=False)
    return {"n_soma_raw": _count(raw_soma), "n_soma_kept": int(soma.max()), "n_pairs": len(pairs)}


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
