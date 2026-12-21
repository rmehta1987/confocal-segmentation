"""Step 4 driver: score both methods on the held-out test crops, project runtime, apply the decision rule.

docs/pilot_benchmark_plan.md §4.4. Reads ground truth from `paths.gt_dir/<crop_id>/` and
predictions from `out_dir/results/<method>/<crop_id>/`, all in the §5 contract. Refuses to
score crops without ground truth. `--synthetic` is the smoke test: it scores a generated
case with a known answer, checks it, and writes only under eval_synthetic/.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from pilotbench import metrics as M
from pilotbench.io import load_config, read_labels
from pilotbench.linking import touches_xy_border
from pilotbench.synthetic import EXPECTED, make_case


def score_crop(
    gt_soma: np.ndarray, gt_nuc: np.ndarray, gt_links: dict[int, int],
    pred_soma: np.ndarray, pred_nuc: np.ndarray, pred_links: dict[int, int], cfg: dict,
) -> dict:
    """Score one crop for one method: soma and PC-nucleus detection, and linked pairs.

    Shapes: all masks are (Z, Y, X) label arrays of the crop's shape, already through the
    shared post-processing (methods) or `prepare_gt` (ground truth). Link maps are
    soma_id -> nucleus_id from each side's links.csv.
    """
    e = cfg["eval"]
    soma_det, soma_m = M.detection(gt_soma, pred_soma, e["iou_thr"])
    gated = M.restrict_pred_nuclei_to_gt_somata(pred_nuc, gt_soma, e["nuc_gate_dilate_xy_px"])
    nuc_det, nuc_m = M.detection(gt_nuc, gated, e["iou_thr"])
    correct, total = M.linked_pairs_correct(gt_links, pred_links, soma_m, nuc_m)
    return {
        "soma_tp": soma_det.tp, "soma_fp": soma_det.fp, "soma_fn": soma_det.fn,
        "nuc_tp": nuc_det.tp, "nuc_fp": nuc_det.fp, "nuc_fn": nuc_det.fn,
        "jtpr_correct": correct, "jtpr_total": total,
    }


def summarise(per_crop: pd.DataFrame) -> pd.DataFrame:
    """Micro-average per method over all crops and per bucket (counts summed, then F1/JTPR)."""
    rows = []
    for (method, bucket), g in list(per_crop.groupby(["method", "bucket"])) + [
        ((m, "overall"), g) for m, g in per_crop.groupby("method")
    ]:
        s = g[[c for c in g.columns if c.endswith(("_tp", "_fp", "_fn", "_correct", "_total"))]].sum()
        soma = M.Detection(s.soma_tp, s.soma_fp, s.soma_fn)
        nuc = M.Detection(s.nuc_tp, s.nuc_fp, s.nuc_fn)
        lo, hi = M.wilson_interval(int(s.jtpr_correct), int(s.jtpr_total))
        rows.append({
            "method": method, "bucket": bucket, "n_crops": len(g), **s.to_dict(),
            "soma_f1": soma.f1, "nuc_f1": nuc.f1,
            "jtpr": s.jtpr_correct / s.jtpr_total if s.jtpr_total else math.nan,
            "jtpr_ci95_lo": lo, "jtpr_ci95_hi": hi,
        })
    return pd.DataFrame(rows)


def load_links(path: Path) -> dict[int, int]:
    """Read links.csv into soma_id -> nucleus_id."""
    df = pd.read_csv(path)
    return dict(zip(df["soma_id"].astype(int), df["nucleus_id"].fillna(0).astype(int)))


def run_synthetic(cfg: dict) -> int:
    """Score the synthetic case and check it against the hand-computed EXPECTED values."""
    c = make_case()
    got = score_crop(c["gt_soma"], c["gt_nuc"], c["gt_links"], c["pred_soma"], c["pred_nuc"], c["pred_links"], cfg)
    out = Path(cfg["paths"]["out_dir"]) / "eval_synthetic"
    out.mkdir(parents=True, exist_ok=True)
    per_crop = pd.DataFrame([{"method": "SYNTHETIC", "crop_id": "synthetic", "bucket": "hard", **got}])
    summary = summarise(per_crop)
    summary.to_csv(out / "SYNTHETIC_metrics_summary.csv", index=False)
    ok = all(got[k] == v for k, v in EXPECTED.items())
    print("SYNTHETIC smoke test (not data):", json.dumps(got))
    print(summary[["bucket", "soma_f1", "nuc_f1", "jtpr"]].to_string(index=False))
    print("expected soma_f1=0.8889 nuc_f1=1.0 jtpr=0.4 ->", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def runtime_projection(cfg: dict, out: Path, methods: list[str], vfm: str) -> pd.DataFrame | None:
    """Project node-hours from each method's full-tile runtime.json; None if any is missing."""
    rt = {}
    for m in methods:
        p = out / "results" / m / "fulltile" / "runtime.json"
        if not p.exists():
            print(f"runtime projection skipped: {p} missing (time one full tile with frozen parameters first)")
            return None
        rt[m] = json.loads(p.read_text())
    hw = cfg["hardware"]
    rows = []
    for label, n in cfg["eval"]["projection_tiles"].items():
        proj = M.project_node_hours(
            n, rt["fiji"]["wall_clock_s"], rt["fiji"]["cpus_used"], rt["fiji"]["peak_host_rss_gb"],
            rt[vfm]["wall_clock_s"], hw["amd"]["cores"], hw["amd"]["ram_gb"], hw["gpu_node"]["gpus"],
        )
        vram = rt[vfm].get("peak_vram_nvml_gb") or rt[vfm].get("peak_vram_torch_gb")
        rows.append({"scope": label, **proj, "vfm_peak_vram_gb": vram, "vram_headroom_gb": hw["gpu_node"]["vram_gb"] - vram if vram else math.nan})
    return pd.DataFrame(rows)


def main() -> int:
    """Evaluate test crops for the given methods and write metrics, projection and decision.md."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", required=True)
    ap.add_argument("--methods", nargs="+", default=None, help="default: fiji and cellpose.model from the config")
    ap.add_argument("--synthetic", action="store_true", help="smoke test on generated data only")
    args = ap.parse_args()
    cfg = load_config(args.config)
    if args.synthetic:
        return run_synthetic(cfg)
    vfm = cfg["cellpose"]["model"]
    args.methods = args.methods or ["fiji", vfm]

    out = Path(cfg["paths"]["out_dir"])
    gt_root = Path(cfg["paths"]["gt_dir"])
    tests = [d for d in cfg["crops"] if d["split"] == "test"]
    missing = [d["crop_id"] for d in tests if not (gt_root / d["crop_id"] / "soma_mask.tif").exists()]
    if not tests or missing:
        # Plan §4.4: no result for real data until the test crops are annotated.
        print(f"refusing to score: test crops={len(tests)}, without ground truth={missing}", file=sys.stderr)
        return 1
    bad_buckets = sorted({d["bucket"] for d in tests} - {"standard", "hard"})
    if bad_buckets or "hard" not in {d["bucket"] for d in tests}:
        print(f"refusing to score: buckets must be 'standard'/'hard' with >=1 hard test crop (bad: {bad_buckets})", file=sys.stderr)
        return 1

    rows = []
    for d in tests:
        g = gt_root / d["crop_id"]
        gt = (read_labels(g / "soma_mask.tif"), read_labels(g / "nuc_mask.tif"), load_links(g / "links.csv"))
        # GT must come from scripts/prepare_gt.py; a border-touching GT object is a false
        # negative no method can match, since every method's border objects are removed.
        if touches_xy_border(gt[0]) or touches_xy_border(gt[1]):
            print(f"{d['crop_id']}: ground truth touches the X/Y border; run prepare_gt.py", file=sys.stderr)
            return 1
        for m in args.methods:
            r = out / "results" / m / d["crop_id"]
            s = score_crop(*gt, read_labels(r / "soma_mask.tif"), read_labels(r / "nuc_mask.tif"), load_links(r / "links.csv"), cfg)
            rows.append({"method": m, "crop_id": d["crop_id"], "bucket": d["bucket"], **s})
    ev = out / "eval"
    ev.mkdir(parents=True, exist_ok=True)
    per_crop = pd.DataFrame(rows)
    per_crop.to_csv(ev / "metrics_per_crop.csv", index=False)
    summary = summarise(per_crop)
    summary.to_csv(ev / "metrics_summary.csv", index=False)
    print(summary.to_string(index=False))

    proj = runtime_projection(cfg, out, args.methods, vfm)
    lines = [
        "# Pilot decision", "",
        "Generated by scripts/04_evaluate.py. Heuristic go/no-go (plan §4.4); no significance claim.",
        "JTPR intervals pool pairs across crops as if independent; pairs within a crop are not, so the",
        "intervals are optimistic. The 5-point margin is absolute and inclusive.", "",
    ]
    lines += ["## Metrics", "", summary.to_markdown(index=False) if hasattr(summary, "to_markdown") else summary.to_string(index=False), ""]
    if proj is not None:
        proj.to_csv(ev / "runtime_projection.csv", index=False)
        hard = summary[summary.bucket == "hard"].set_index("method")
        one = proj[proj.scope == "one_section"].iloc[0]
        lines += ["## Runtime projection", "", proj.to_string(index=False), ""]
        try:
            verdict = M.decide(
                int(hard.loc["fiji", "jtpr_correct"]), int(hard.loc["fiji", "jtpr_total"]),
                int(hard.loc[vfm, "jtpr_correct"]), int(hard.loc[vfm, "jtpr_total"]),
                one.fiji_node_hours, one.vfm_node_hours, cfg["eval"]["decision_margin_pts"],
            )
            lines += [f"## Decision: **{verdict}**"]
        except (KeyError, ValueError) as exc:
            lines += [f"## Decision: not made ({exc})"]
    else:
        lines += ["## Decision: not made", "", "Full-tile timings missing for at least one method."]
    (ev / "decision.md").write_text("\n".join(lines) + "\n")
    print(f"wrote {ev}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
