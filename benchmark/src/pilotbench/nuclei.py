"""Find each Purkinje-cell nucleus as the enclosed dark region of the PC marker inside its soma.

Measured on the tuning crops (2026-12-21): where an optical section cuts through a PC nucleus,
the nucleus is a dark hole in the PC-marker channel and is not brighter than the cytoplasm in
DAPI either (often one bright DAPI dot sits inside it), while granule-cell nuclei outside are
small and bright. A whole-crop nucleus model or threshold therefore finds granule nuclei only,
and a per-soma DAPI threshold splits the soma interior from its rim instead of finding the
nucleus. This module looks for the hole instead.

The same function runs on every method's soma masks after the shared post-processing, so the
nucleus step does not favour either segmenter. Parameters are in µm and live in the config
under `soma_nuclei`.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import ndimage as ndi


@dataclass
class SomaNucleusParams:
    """Parameters of `nuclei_in_somata`, all lengths in µm.

    Attributes:
        smooth_xy_um, smooth_z_um: Gaussian sigma applied to the PC marker before thresholding.
        hole_frac: a voxel is "dark" if its smoothed PC marker is below this fraction of the
            soma's 75th percentile in the same plane.
        erode_um: in-plane erosion of the hole-filled soma, so the dark background just outside
            the membrane is not mistaken for a hole.
        max_rim_contact: largest fraction of a candidate's voxels allowed on the in-plane rim of
            the search region; a nucleus is enclosed by cytoplasm, a dim crescent at the edge is not.
        min_d_um, max_d_um: accepted range of the equivalent diameter of the candidate's largest
            in-plane cross-section (cross-section, not volume, because the 12.6 µm stack
            truncates nuclei in z).
        max_contrast: largest accepted ratio of median plane-normalised PC marker inside the
            candidate to that in the rest of the soma (a real hole is clearly darker).
        min_region_vox: somata whose search region is smaller than this are skipped.
        min_plane_vox: planes where the search region is smaller than this (soma caps) are
            left out, because a per-plane normalisation is meaningless on a few pixels.
    """

    smooth_xy_um: float = 0.6
    smooth_z_um: float = 0.45
    erode_um: float = 1.0
    max_rim_contact: float = 0.15
    min_d_um: float = 5.0
    max_d_um: float = 14.0
    max_contrast: float = 0.7
    min_region_vox: int = 2000
    min_plane_vox: int = 200
    hole_frac: float = 0.5

    @classmethod
    def from_dict(cls, d: dict | None) -> "SomaNucleusParams":
        """Build from the config's `soma_nuclei` block (missing keys keep their defaults)."""
        return cls(**(d or {}))


def _fill_holes_per_plane(mask: np.ndarray) -> np.ndarray:
    """Fill enclosed holes in every z-plane of a (Z, Y, X) boolean mask."""
    out = mask.copy()
    for z in range(mask.shape[0]):
        if mask[z].any():
            out[z] = ndi.binary_fill_holes(mask[z])
    return out


def _disk(radius_px: int) -> np.ndarray:
    """(1, 2r+1, 2r+1) in-plane disk structuring element."""
    r = max(int(radius_px), 0)
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    return (yy ** 2 + xx ** 2 <= r * r)[None]


def nuclei_in_somata(
    pc: np.ndarray, soma: np.ndarray, voxel_um: tuple[float, float, float], params: SomaNucleusParams,
    candidates_out: np.ndarray | None = None,
) -> tuple[np.ndarray, list[dict]]:
    """Return one nucleus label per soma where an enclosed dark PC-marker region is found.

    Shapes: `pc` and `soma` are (Z, Y, X); `voxel_um` is (dz, dy, dx). The returned nucleus
    label equals the id of the soma it was found in (0 elsewhere), so the link is implicit.
    Somata with no accepted candidate get no nucleus; in a 12.6 µm stack the nucleus may lie
    outside the imaged depth.

    Args:
        candidates_out: optional (Z, Y, X) integer array; if given, every soma's best
            candidate is written into it (soma id), accepted or not, for QC figures.

    Returns:
        (nucleus labels as uint16, one diagnostic dict per soma: id, status, threshold,
        contrast, rim contact, max cross-section diameter in µm, volume in µm³).
    """
    dz, dy, dx = voxel_um
    sm = ndi.gaussian_filter(pc.astype(np.float32), (params.smooth_z_um / dz, params.smooth_xy_um / dy, params.smooth_xy_um / dx))
    out = np.zeros(soma.shape, np.uint16)
    diag: list[dict] = []
    erode = _disk(round(params.erode_um / dx))
    ring = _disk(1)
    vox_um3 = dz * dy * dx
    for s, sl in enumerate(ndi.find_objects(soma), start=1):
        if sl is None:
            continue
        m = soma[sl] == s
        region = ndi.binary_erosion(_fill_holes_per_plane(m), structure=erode)
        rec = {"soma_id": s, "status": "", "threshold": np.nan, "contrast": np.nan, "rim_contact": np.nan, "max_d_um": np.nan, "volume_um3": np.nan}
        if region.sum() < params.min_region_vox:
            rec["status"] = "region_too_small"
            diag.append(rec)
            continue
        # Normalise each plane by the soma's own 75th percentile in that plane. Without this
        # the threshold follows the stack's intensity gradient in z (the top 4–6 planes of the
        # tuning crops are dimmer overall) and marks whole planes "dark" instead of the hole.
        x = sm[sl].copy()
        for zz in range(x.shape[0]):
            if region[zz].sum() < params.min_plane_vox:
                region[zz] = False
                continue
            x[zz] /= max(float(np.percentile(x[zz][region[zz]], 75)), 1e-6)
        if region.sum() < params.min_region_vox:
            rec["status"] = "region_too_small"
            diag.append(rec)
            continue
        # Fixed relative threshold: the hole is a small fraction of the soma, so a histogram
        # split (Otsu) lands near the soma median instead of at the hole (tuning crops).
        t = params.hole_frac
        low = (x < t) & region
        lab, n = ndi.label(low)
        if n == 0:
            rec["status"] = "no_dark_region"
            diag.append(rec)
            continue
        # In-plane rim of the search region: z-end planes are not rim, since a nucleus
        # truncated by the stack is still enclosed in x and y.
        rim = region & ~ndi.binary_erosion(region, structure=ring)
        sizes = np.bincount(lab.ravel(), minlength=n + 1)
        on_rim = np.bincount(lab[rim].ravel(), minlength=n + 1)
        best, best_size = 0, 0
        for k in range(1, n + 1):
            if on_rim[k] / sizes[k] <= params.max_rim_contact and sizes[k] > best_size:
                best, best_size = k, sizes[k]
        if best == 0:
            rec.update(status="only_rim_regions", threshold=float(t))
            diag.append(rec)
            continue
        cand = _fill_holes_per_plane(lab == best)
        if candidates_out is not None:
            cv = candidates_out[sl]
            cv[cand & (cv == 0)] = s
        areas = cand.sum(axis=(1, 2)) * dy * dx
        d_max = float(2 * np.sqrt(areas.max() / np.pi))
        contrast = float(np.median(x[cand]) / max(np.median(x[region & ~cand]), 1e-6))
        rec.update(threshold=float(t), contrast=contrast, rim_contact=float(on_rim[best] / sizes[best]), max_d_um=d_max, volume_um3=float(cand.sum() * vox_um3))
        if not (params.min_d_um <= d_max <= params.max_d_um):
            rec["status"] = "size_out_of_range"
        elif contrast > params.max_contrast:
            rec["status"] = "low_contrast"
        else:
            rec["status"] = "ok"
            view = out[sl]
            view[cand & (view == 0)] = s
        diag.append(rec)
    return out, diag
