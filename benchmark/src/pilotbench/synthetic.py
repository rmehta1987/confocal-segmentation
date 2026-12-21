"""Synthetic label volumes with a hand-computable score, for the step 4 smoke test and unit tests.

docs/pilot_benchmark_plan.md §4.4 smoke test: "a copy of a mask with one object deleted and
one link swapped", so F1 and linked JTPR can be checked against values worked out by hand.
Nothing produced here is data; every output path and table is labelled synthetic.
"""

from __future__ import annotations

import numpy as np

# Expected scores for `make_case()` with the defaults (5 somata, each with one nucleus):
#   somata: pred drops soma 1 -> TP 4, FP 0, FN 1, F1 = 8/9
#   nuclei: all 5 nuclei kept in pred -> TP 5, F1 = 1
#   linked: soma 1 missing breaks pair 1; links of somata 2 and 3 swapped break pairs 2, 3
#           -> 2 of 5 pairs correct, JTPR = 0.4
EXPECTED = {"soma_tp": 4, "soma_fp": 0, "soma_fn": 1, "nuc_tp": 5, "nuc_fp": 0, "nuc_fn": 0, "jtpr_correct": 2, "jtpr_total": 5}


def _ball(shape: tuple[int, int, int], centre: tuple[float, float, float], radius_vox: tuple[float, float, float]) -> np.ndarray:
    """Boolean ellipsoid; anisotropic radii mimic dz > dx."""
    zz, yy, xx = np.ogrid[: shape[0], : shape[1], : shape[2]]
    rz, ry, rx = radius_vox
    cz, cy, cx = centre
    return ((zz - cz) / rz) ** 2 + ((yy - cy) / ry) ** 2 + ((xx - cx) / rx) ** 2 <= 1.0


def make_case(n: int = 5, shape: tuple[int, int, int] = (28, 128, 640)) -> dict:
    """Build GT and a perturbed prediction: soma labels, nucleus labels and link maps.

    Somata are spaced along X away from every X/Y border, so border removal keeps them all
    and the expected counts above hold exactly.

    Returns:
        dict with `gt_soma`, `gt_nuc`, `gt_links`, `pred_soma`, `pred_nuc`, `pred_links`
        (link maps are soma_id -> nucleus_id).
    """
    gt_soma = np.zeros(shape, np.uint16)
    gt_nuc = np.zeros(shape, np.uint16)
    for i in range(1, n + 1):
        cx = 64 + (i - 1) * 120
        gt_soma[_ball(shape, (14, 64, cx), (10, 40, 40))] = i
        gt_nuc[_ball(shape, (14, 64, cx), (6, 14, 14))] = i
    gt_links = {i: i for i in range(1, n + 1)}

    pred_soma = gt_soma.copy()
    pred_soma[pred_soma == 1] = 0
    pred_nuc = gt_nuc.copy()
    pred_links = {i: i for i in range(2, n + 1)}
    pred_links[2], pred_links[3] = 3, 2
    return {"gt_soma": gt_soma, "gt_nuc": gt_nuc, "gt_links": gt_links, "pred_soma": pred_soma, "pred_nuc": pred_nuc, "pred_links": pred_links}
