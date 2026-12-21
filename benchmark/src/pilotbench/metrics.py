"""Step 4 scoring: 3D detection F1, linked joint true-positive rate, runtime projection, decision.

Implements docs/pilot_benchmark_plan.md §4.4. Every function takes label arrays or tables
already passed through `linking.remove_xy_border`, so ground truth and both methods are
scored on identical terms. Nothing here reads raw data or produces a number without
ground truth; the decision function refuses to decide on synthetic inputs silently.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction

import numpy as np
from scipy import ndimage
from scipy.optimize import linear_sum_assignment


def iou_matrix(gt: np.ndarray, pred: np.ndarray) -> np.ndarray:
    """Return the (n_gt, n_pred) 3D IoU matrix of two label volumes of equal shape.

    One joint bincount over the volume gives every intersection at once; unions follow
    from per-label volumes. Row/column 0 (background) are dropped from the result.
    """
    if gt.shape != pred.shape:
        raise ValueError(f"shape mismatch {gt.shape} vs {pred.shape}")
    n_g, n_p = int(gt.max()), int(pred.max())
    if n_g == 0 or n_p == 0:
        return np.zeros((n_g, n_p))
    joint = np.bincount(
        gt.astype(np.int64).ravel() * (n_p + 1) + pred.astype(np.int64).ravel(),
        minlength=(n_g + 1) * (n_p + 1),
    ).reshape(n_g + 1, n_p + 1)
    inter = joint[1:, 1:].astype(float)
    vol_g = joint[1:, :].sum(axis=1, keepdims=True)
    vol_p = joint[:, 1:].sum(axis=0, keepdims=True)
    union = vol_g + vol_p - inter
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(union > 0, inter / union, 0.0)


def match(gt: np.ndarray, pred: np.ndarray, iou_thr: float = 0.5) -> dict[int, int]:
    """One-to-one matching of GT to predicted labels at IoU ≥ `iou_thr`.

    Above 0.5 a match is unique by construction, but the Hungarian assignment also keeps
    the result one-to-one if the threshold is ever lowered for a sensitivity check.

    Returns:
        gt_id -> pred_id for matched pairs (label ids, 1-based).
    """
    iou = iou_matrix(gt, pred)
    if iou.size == 0:
        return {}
    cost = np.where(iou >= iou_thr, -iou, 0.0)
    rows, cols = linear_sum_assignment(cost)
    return {int(r) + 1: int(c) + 1 for r, c in zip(rows, cols) if iou[r, c] >= iou_thr}


@dataclass
class Detection:
    """True positives, false positives and false negatives for one class on one or more crops."""

    tp: int
    fp: int
    fn: int

    @property
    def f1(self) -> float:
        """F1 = 2TP / (2TP + FP + FN); NaN when there is nothing to score."""
        d = 2 * self.tp + self.fp + self.fn
        return 2 * self.tp / d if d else float("nan")

    def __add__(self, other: "Detection") -> "Detection":
        """Pool counts across crops (micro-averaging)."""
        return Detection(self.tp + other.tp, self.fp + other.fp, self.fn + other.fn)


def detection(gt: np.ndarray, pred: np.ndarray, iou_thr: float = 0.5) -> tuple[Detection, dict[int, int]]:
    """Score one class on one crop; also return the matching for the linked-pair score."""
    m = match(gt, pred, iou_thr)
    n_g = len(np.unique(gt[gt > 0]))
    n_p = len(np.unique(pred[pred > 0]))
    return Detection(tp=len(m), fp=n_p - len(m), fn=n_g - len(m)), m


def restrict_pred_nuclei_to_gt_somata(pred_nuc: np.ndarray, gt_soma: np.ndarray, dilate_xy_px: int) -> np.ndarray:
    """Keep only predicted nuclei whose centroid lies in a slightly dilated GT soma.

    DAPI stains every nucleus, and the granular layer next to the PC band is packed with
    small ones that the ground truth deliberately does not annotate (plan §3, "Nuclei as
    one class" row; Q4). Gating by the GT soma, not by each method's own soma mask, keeps
    the nucleus score independent of how well that method found somata.

    Args:
        dilate_xy_px: in-plane dilation of the GT soma mask so a PC nucleus whose centroid
            sits on the soma boundary (soma marker often dim over the nucleus) is not lost.
            Z is not dilated: the stack is already thinner than a soma.
    """
    n = int(pred_nuc.max())
    if n == 0:
        return pred_nuc.copy()
    struct = np.zeros((1, 2 * dilate_xy_px + 1, 2 * dilate_xy_px + 1), bool)
    yy, xx = np.ogrid[-dilate_xy_px : dilate_xy_px + 1, -dilate_xy_px : dilate_xy_px + 1]
    struct[0] = yy**2 + xx**2 <= dilate_xy_px**2
    gate = ndimage.binary_dilation(gt_soma > 0, structure=struct)
    cents = ndimage.center_of_mass(np.ones_like(pred_nuc), pred_nuc, index=np.arange(1, n + 1))
    keep = [
        i + 1
        for i, c in enumerate(cents)
        if not np.isnan(c[0]) and gate[tuple(int(round(v)) for v in c)]
    ]
    return np.where(np.isin(pred_nuc, keep), pred_nuc, 0)


def linked_pairs_correct(
    gt_links: dict[int, int],
    pred_links: dict[int, int],
    soma_match: dict[int, int],
    nuc_match: dict[int, int],
) -> tuple[int, int]:
    """Count GT soma–nucleus pairs recovered exactly by the prediction.

    A GT pair (s, n) is correct only if s matched predicted soma s', n matched predicted
    nucleus n', and the prediction linked n' to s' (plan §4.4 "Linked JTPR").

    Args:
        gt_links, pred_links: soma_id -> nucleus_id (0 or absent = no nucleus), from each
            side's `links.csv`.

    Returns:
        (correct, total GT pairs).
    """
    total = correct = 0
    for s, n in gt_links.items():
        if not n:
            continue
        total += 1
        ps, pn = soma_match.get(s), nuc_match.get(n)
        if ps is not None and pn is not None and pred_links.get(ps) == pn:
            correct += 1
    return correct, total


def wilson_interval(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson score interval for a proportion k/n; (nan, nan) when n = 0.

    Reported next to JTPR because with tens of pairs a 5-point difference is inside the
    sampling noise (plan §4.4); the interval makes that visible in the report.
    """
    if n == 0:
        return float("nan"), float("nan")
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, centre - half), min(1.0, centre + half)


def project_node_hours(
    n_tiles: int,
    t_fiji_s: float,
    fiji_cpus_used: float,
    fiji_peak_gb: float,
    t_vfm_s: float,
    amd_cores: int = 128,
    amd_ram_gb: float = 250.0,
    gpus_per_node: int = 4,
) -> dict[str, float]:
    """Node-hours to process `n_tiles` with each method on the allowed hardware.

    Fiji: k = min(cores / CPUs one job actually keeps busy, RAM / peak RAM per job) tiles
    run at once on one `amd` node. CPUs used is measured ((user + sys) / wall from
    `runtime.json`), not the Slurm allocation: the Fiji smoke job was allocated 8 CPUs but
    kept ~1.15 busy, and using the allocation overstated Fiji's node-hours ~7x. Cellpose: one
    tile per GPU, 4 GPUs on midway3-0282. The two numbers are node-hours on different node
    types, not identical units (plan §4.4).

    Args:
        t_fiji_s, t_vfm_s: seconds per full 1024 x 1024 x 28 tile including I/O, from the
            full-tile runs with frozen parameters, never from smoke tests or crop times.
        fiji_cpus_used: measured CPU-seconds per wall-second of one Fiji job; rounded up.
    """
    per_job = max(1, math.ceil(fiji_cpus_used - 1e-9))
    k = max(1, min(amd_cores // per_job, int(amd_ram_gb // max(fiji_peak_gb, 1e-3))))
    fiji_h = n_tiles * t_fiji_s / k / 3600
    vfm_h = n_tiles * t_vfm_s / gpus_per_node / 3600
    return {"n_tiles": n_tiles, "fiji_cpus_per_job": per_job, "fiji_tiles_per_node": k, "fiji_node_hours": fiji_h, "vfm_node_hours": vfm_h}


def decide(
    fiji_correct: int, fiji_total: int, vfm_correct: int, vfm_total: int,
    fiji_node_h: float, vfm_node_h: float, margin_pts: float = 5.0,
) -> str:
    """Apply the plan's go/no-go rule (§4.4) and return "fiji" or "vfm".

    Fiji wins only if its Hard-bucket linked JTPR is within `margin_pts` absolute
    percentage points of the VFM's (inclusive) AND its projected node-hours for one section
    are lower. JTPRs are compared as exact fractions of pair counts: with ~20 pairs a gap
    of exactly 5 points is common, and float subtraction (0.80 - 0.75 = 0.0500...04) would
    flip the verdict on rounding.
    """
    if fiji_total == 0 or vfm_total == 0 or any(math.isnan(v) for v in (fiji_node_h, vfm_node_h)):
        raise ValueError("decision needs Hard-bucket GT pairs and full-tile timings for both methods")
    gap = Fraction(vfm_correct, vfm_total) - Fraction(fiji_correct, fiji_total)
    close = gap * 100 <= Fraction(str(margin_pts))
    return "fiji" if close and fiji_node_h < vfm_node_h else "vfm"
