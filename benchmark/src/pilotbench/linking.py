"""Post-processing shared by Fiji, Cellpose and the ground truth: border removal and soma–nucleus linking.

Implements the "common post-processing" of docs/pilot_benchmark_plan.md §4.3 and the
`links.csv` contract of §5. Running the identical code on every method's raw labels and
on the annotations is what keeps the comparison fair: neither method gets its own
border or linking rule.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from skimage.segmentation import relabel_sequential


def remove_xy_border(labels: np.ndarray) -> np.ndarray:
    """Delete objects touching the crop's X or Y border, keep Z-touching ones, relabel 1..N.

    A crop edge is artificial, so an object cut by it cannot be scored. The stack (~12.5 µm)
    is thinner than a soma (~17 µm), so almost every soma touches the first or last plane;
    removing those would remove nearly everything (plan §3, "Remove X/Y border" row).

    Shapes: `labels` is (Z, Y, X) integer; output has the same shape, uint16-compatible.
    """
    edge = np.concatenate(
        [labels[:, 0, :].ravel(), labels[:, -1, :].ravel(), labels[:, :, 0].ravel(), labels[:, :, -1].ravel()]
    )
    touching = np.unique(edge)
    touching = touching[touching > 0]
    out = labels.copy()
    out[np.isin(out, touching)] = 0
    out, _, _ = relabel_sequential(out)
    return out


def filter_volume(labels: np.ndarray, voxel_um3: float, vmin_um3: float, vmax_um3: float) -> np.ndarray:
    """Delete objects outside [vmin, vmax] µm³ and relabel 1..N.

    Applied identically to every method's raw output (never to ground truth), so a size
    prior is not an advantage of one pipeline: the first review found Fiji filtered
    300–10,000 µm³ somata inside its macro while Cellpose kept 15-voxel fragments.
    """
    n = int(labels.max())
    if n == 0:
        return labels.copy()
    vol_um3 = np.bincount(labels.ravel(), minlength=n + 1) * voxel_um3
    bad = np.flatnonzero((vol_um3 < vmin_um3) | (vol_um3 > vmax_um3))
    out = np.where(np.isin(labels, bad[bad > 0]), 0, labels)
    out, _, _ = relabel_sequential(out)
    return out


def touches_xy_border(labels: np.ndarray) -> bool:
    """True if any label reaches the X or Y border (used to validate prepared ground truth)."""
    return bool(labels[:, 0, :].any() or labels[:, -1, :].any() or labels[:, :, 0].any() or labels[:, :, -1].any())


@dataclass
class TileContext:
    """Where a crop sits, needed to turn crop voxels into tile and stage coordinates.

    Attributes:
        crop_x0_px, crop_y0_px: crop offset inside the tile; centroids are reported from the
            tile origin, so results from several crops of one tile share one frame.
        tile_w_px, tile_h_px: tile size, for `edge_dist_px` to the tile (not crop) edge,
            which is what the later cross-tile ownership rule needs (plan §4.1).
        x0_um, y0_um, z0_um: stage origin of the tile; NaN when unknown. Global centroids
            are provisional until the stage-axis signs are verified (plan §5).
        stage_source: provenance of the stage origin, copied into every row.
    """

    method: str
    crop_id: str
    tile_id: str
    crop_x0_px: int
    crop_y0_px: int
    tile_w_px: int
    tile_h_px: int
    dx_um: float
    dy_um: float
    dz_um: float
    x0_um: float = float("nan")
    y0_um: float = float("nan")
    z0_um: float = float("nan")
    stage_source: str = "none"


def _centroids_and_volumes(labels: np.ndarray, n: int) -> tuple[np.ndarray, np.ndarray]:
    """Return voxel-space centroids (n+1, 3) in (z, y, x) and voxel counts (n+1,) per label.

    Index 0 is background and is left at zero. bincount over flat indices is used rather
    than regionprops because it is one pass over the volume regardless of object count.
    """
    flat = labels.ravel()
    vol = np.bincount(flat, minlength=n + 1).astype(np.int64)
    zz, yy, xx = np.indices(labels.shape, sparse=False)
    cent = np.zeros((n + 1, 3))
    with np.errstate(invalid="ignore", divide="ignore"):
        for k, coord in enumerate((zz, yy, xx)):
            cent[:, k] = np.bincount(flat, weights=coord.ravel(), minlength=n + 1) / np.maximum(vol, 1)
    return cent, vol


def link_nuclei(soma: np.ndarray, nuc: np.ndarray, min_containment: float) -> dict[int, dict]:
    """Assign each nucleus to the soma containing most of its voxels.

    A nucleus links to soma s if s holds the largest share of its voxels and that share is
    at least `min_containment`. When several nuclei pass for one soma, the one with the
    largest overlap wins and `n_nuclei_in_soma` records how many competed, so a merged soma
    (two cells, one label) is visible in the table rather than hidden.

    Args:
        min_containment: fraction of the nucleus that must lie inside the soma (config
            `linking.min_containment`, start 0.5). Guards against a nucleus that only grazes
            a soma edge being called its parent.

    Returns:
        soma_id -> {"nucleus_id", "containment_frac", "n_nuclei_in_soma"}; somata without a
        passing nucleus are absent (they become rows with `nucleus_id = 0`).
    """
    n_s, n_n = int(soma.max()), int(nuc.max())
    if n_s == 0 or n_n == 0:
        return {}
    # Joint histogram of (nucleus id, soma id) over all voxels in one bincount pass.
    pair = nuc.astype(np.int64).ravel() * (n_s + 1) + soma.astype(np.int64).ravel()
    joint = np.bincount(pair, minlength=(n_n + 1) * (n_s + 1)).reshape(n_n + 1, n_s + 1)
    nuc_vol = joint.sum(axis=1)
    best: dict[int, dict] = {}
    counts: dict[int, int] = {}
    for nid in range(1, n_n + 1):
        if nuc_vol[nid] == 0:
            continue
        row = joint[nid, 1:]
        sid = int(np.argmax(row)) + 1
        frac = row[sid - 1] / nuc_vol[nid]
        if frac < min_containment:
            continue
        counts[sid] = counts.get(sid, 0) + 1
        if sid not in best or row[sid - 1] > best[sid]["_overlap"]:
            best[sid] = {"nucleus_id": nid, "containment_frac": float(frac), "_overlap": int(row[sid - 1])}
    for sid, rec in best.items():
        rec.pop("_overlap")
        rec["n_nuclei_in_soma"] = counts[sid]
    return best


def links_table(
    soma: np.ndarray, nuc: np.ndarray, ctx: TileContext, min_containment: float,
    links: dict[int, dict] | None = None,
) -> list[dict]:
    """Build the `links.csv` rows (plan §5) for already border-cleaned masks.

    Local centroids are µm from the tile origin (crop offset added); global = stage origin
    + local. `edge_dist_px` is from the soma centroid to the nearest tile X/Y edge.

    Args:
        links: soma_id -> {"nucleus_id", "containment_frac", "n_nuclei_in_soma"} to use
            instead of containment linking; ground truth passes the annotator's table here
            so a human link decision is never overwritten by the overlap rule.
    """
    n_s, n_n = int(soma.max()), int(nuc.max())
    s_cent, s_vol = _centroids_and_volumes(soma, n_s)
    n_cent, n_vol = _centroids_and_volumes(nuc, n_n)
    if links is None:
        links = link_nuclei(soma, nuc, min_containment)
    z_last = soma.shape[0] - 1
    touches_z = set(np.unique(soma[0])) | set(np.unique(soma[z_last]))

    def to_um(c: np.ndarray) -> tuple[float, float, float]:
        """Crop voxel (z, y, x) -> (x, y, z) µm from the tile origin; adds the crop offset in X/Y only."""
        z, y, x = c
        return ((x + ctx.crop_x0_px) * ctx.dx_um, (y + ctx.crop_y0_px) * ctx.dy_um, z * ctx.dz_um)

    rows = []
    for sid in range(1, n_s + 1):
        if s_vol[sid] == 0:
            continue
        sx, sy, sz = to_um(s_cent[sid])
        tx = s_cent[sid][2] + ctx.crop_x0_px
        ty = s_cent[sid][1] + ctx.crop_y0_px
        link = links.get(sid)
        nid = link["nucleus_id"] if link else 0
        nx, ny, nz = to_um(n_cent[nid]) if nid else (float("nan"),) * 3
        rows.append(
            {
                "method": ctx.method,
                "crop_id": ctx.crop_id,
                "tile_id": ctx.tile_id,
                "soma_id": sid,
                "nucleus_id": nid,
                "containment_frac": link["containment_frac"] if link else float("nan"),
                "n_nuclei_in_soma": link["n_nuclei_in_soma"] if link else 0,
                "soma_cx_um": sx,
                "soma_cy_um": sy,
                "soma_cz_um": sz,
                "nuc_cx_um": nx,
                "nuc_cy_um": ny,
                "nuc_cz_um": nz,
                "soma_gx_um": ctx.x0_um + sx,
                "soma_gy_um": ctx.y0_um + sy,
                "soma_gz_um": ctx.z0_um + sz,
                "nuc_gx_um": ctx.x0_um + nx,
                "nuc_gy_um": ctx.y0_um + ny,
                "nuc_gz_um": ctx.z0_um + nz,
                "edge_dist_px": float(min(tx, ctx.tile_w_px - 1 - tx, ty, ctx.tile_h_px - 1 - ty)),
                "soma_vol_vox": int(s_vol[sid]),
                "nuc_vol_vox": int(n_vol[nid]) if nid else 0,
                "touches_z": sid in touches_z,
                "crop_x0_px": ctx.crop_x0_px,
                "crop_y0_px": ctx.crop_y0_px,
                "X0_um": ctx.x0_um,
                "Y0_um": ctx.y0_um,
                "Z0_um": ctx.z0_um,
                "stage_source": ctx.stage_source,
                "dx_um": ctx.dx_um,
                "dy_um": ctx.dy_um,
                "dz_um": ctx.dz_um,
            }
        )
    return rows
