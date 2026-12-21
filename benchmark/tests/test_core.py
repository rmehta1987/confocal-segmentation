"""Unit tests for the pilot's shared logic: border removal, linking, scoring, metadata parsing.

Run by the step 4 smoke job (slurm/04_eval.sbatch with SYNTHETIC=1). No test reads raw data;
expected values are worked out by hand in each test or in pilotbench.synthetic.EXPECTED.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from pilotbench import metrics as M
from pilotbench.crops import CropSpec, bfconvert_command
from pilotbench.io import unit_to_um
from pilotbench.linking import TileContext, link_nuclei, links_table, remove_xy_border
from pilotbench.manifest import parse_omexml
from pilotbench.synthetic import EXPECTED, make_case


def test_synthetic_case_scores_match_hand_values():
    c = make_case()
    soma, sm = M.detection(c["gt_soma"], c["pred_soma"])
    nuc, nm = M.detection(c["gt_nuc"], M.restrict_pred_nuclei_to_gt_somata(c["pred_nuc"], c["gt_soma"], 6))
    corr, tot = M.linked_pairs_correct(c["gt_links"], c["pred_links"], sm, nm)
    assert (soma.tp, soma.fp, soma.fn) == (EXPECTED["soma_tp"], EXPECTED["soma_fp"], EXPECTED["soma_fn"])
    assert soma.f1 == pytest.approx(8 / 9)
    assert (nuc.tp, nuc.fp, nuc.fn) == (5, 0, 0)
    assert (corr, tot) == (2, 5)


def test_border_removal_keeps_z_touching_objects():
    lab = np.zeros((5, 20, 20), np.uint16)
    lab[:, 0:3, 5:8] = 1          # touches Y border -> removed
    lab[0:5, 8:12, 8:12] = 2      # spans all z (touches top and bottom) -> kept
    lab[2, 5:7, 17:20] = 3        # touches X border -> removed
    out = remove_xy_border(lab)
    assert out.max() == 1 and (out[:, 8:12, 8:12] == 1).all()


def test_link_requires_containment_and_prefers_largest_overlap():
    soma = np.zeros((1, 10, 30), np.uint16)
    soma[0, :, 0:20] = 1
    nuc = np.zeros_like(soma)
    nuc[0, 2:6, 2:8] = 1      # 24 vox, fully inside
    nuc[0, 2:4, 10:12] = 2    # 4 vox, fully inside but smaller
    nuc[0, 6:8, 18:24] = 3    # 12 vox, 4 inside -> 1/3 < 0.5, not linked
    links = link_nuclei(soma, nuc, 0.5)
    assert links[1]["nucleus_id"] == 1 and links[1]["n_nuclei_in_soma"] == 2


def test_links_table_shifts_crop_offset_and_measures_tile_edge():
    soma = np.zeros((3, 20, 20), np.uint16)
    soma[:, 8:12, 8:12] = 1
    ctx = TileContext("x", "c", "t", crop_x0_px=100, crop_y0_px=50, tile_w_px=1024, tile_h_px=1024,
                      dx_um=0.5, dy_um=0.5, dz_um=1.0, x0_um=1000.0, y0_um=0.0, z0_um=0.0)
    row = links_table(soma, np.zeros_like(soma), ctx, 0.5)[0]
    assert row["soma_cx_um"] == pytest.approx((9.5 + 100) * 0.5)
    assert row["soma_gx_um"] == pytest.approx(1000 + (9.5 + 100) * 0.5)
    assert row["edge_dist_px"] == pytest.approx(9.5 + 50)   # nearest tile edge is y = 0
    assert row["nucleus_id"] == 0 and row["touches_z"]


def test_wilson_interval_bounds():
    lo, hi = M.wilson_interval(2, 5)
    assert 0 < lo < 0.4 < hi < 1


def test_parse_omexml_reads_stage_position_and_units():
    xml = """<OME xmlns="http://www.openmicroscopy.org/Schemas/OME/2016-06"><Image ID="Image:0"><Pixels
      ID="Pixels:0" DimensionOrder="XYCZT" Type="uint16" SignificantBits="12" SizeX="1024" SizeY="1024"
      SizeZ="28" SizeC="4" SizeT="1" PhysicalSizeX="0.3107" PhysicalSizeXUnit="µm" PhysicalSizeY="0.3107"
      PhysicalSizeZ="450" PhysicalSizeZUnit="nm"><Channel ID="Channel:0:0" Name="DAPI"/>
      <Plane TheZ="0" TheC="0" TheT="0" PositionX="12.5" PositionXUnit="mm" PositionY="-3" PositionYUnit="mm"
      PositionZ="100" PositionZUnit="µm"/></Pixels></Image></OME>"""
    r = parse_omexml(xml)[0]
    assert r["dz_um"] == pytest.approx(0.45) and r["significant_bits"] == 12
    assert r["stage_x_um"] == pytest.approx(12500) and r["stage_source"] == "ome_plane"


def test_unit_to_um_rejects_non_length_units():
    assert unit_to_um(1.0, "reference frame") is None
    assert unit_to_um(318198, "nm") == pytest.approx(318.198)


def test_bfconvert_rejects_window_outside_tile():
    spec = CropSpec("c", "t", 0, 600, 0, 512, 512, "standard", "tune")
    with pytest.raises(ValueError):
        bfconvert_command(spec, Path("a.oir"), Path("b.ome.tiff"), 1024, 1024)


def test_read_labels_casts_float_labels_and_rejects_intensities(tmp_path):
    # MorphoLibJ's Label Size Filtering writes float32 labels (seen in the Fiji smoke run).
    import tifffile

    from pilotbench.io import read_labels

    tifffile.imwrite(tmp_path / "lab.tif", np.array([[[0, 1], [2, 2]]], np.float32))
    assert read_labels(tmp_path / "lab.tif").dtype == np.int64
    tifffile.imwrite(tmp_path / "img.tif", np.array([[[0.5, 1.0]]], np.float32))
    with pytest.raises(ValueError):
        read_labels(tmp_path / "img.tif")


def test_parse_original_z_reads_olympus_zposition():
    from pilotbench.manifest import parse_original_z

    dump = "axis basePosition #1: 6431.995\nacquisitionValue zPosition: 6431.995\nzPosition zStagePosition: 6438.0\n"
    assert parse_original_z(dump) == pytest.approx(6431.995)
    assert parse_original_z("no z here") is None


def test_decide_margin_is_exact_and_inclusive():
    # 16/20 vs 15/20 is exactly 5 points: float subtraction gives 5.000000000000004.
    assert M.decide(15, 20, 16, 20, fiji_node_h=1.0, vfm_node_h=2.0) == "fiji"
    assert M.decide(14, 20, 16, 20, fiji_node_h=1.0, vfm_node_h=2.0) == "vfm"
    assert M.decide(15, 20, 16, 20, fiji_node_h=3.0, vfm_node_h=2.0) == "vfm"


def test_projection_packs_fiji_by_measured_cpus():
    p = M.project_node_hours(128, t_fiji_s=3600, fiji_cpus_used=1.15, fiji_peak_gb=1.0, t_vfm_s=3600)
    assert p["fiji_cpus_per_job"] == 2 and p["fiji_tiles_per_node"] == 64
    assert p["fiji_node_hours"] == pytest.approx(2.0) and p["vfm_node_hours"] == pytest.approx(32.0)


def test_filter_volume_drops_out_of_range_and_relabels():
    from pilotbench.linking import filter_volume

    lab = np.zeros((1, 10, 10), np.uint16)
    lab[0, 0:2, 0:2] = 5      # 4 vox
    lab[0, 4:8, 4:8] = 9      # 16 vox
    out = filter_volume(lab, voxel_um3=1.0, vmin_um3=10, vmax_um3=100)
    assert out.max() == 1 and (out == 1).sum() == 16


def test_prepare_gt_drops_nucleus_of_border_soma(tmp_path):
    from pilotbench.runner import prepare_gt

    soma = np.zeros((3, 40, 40), np.uint16)
    soma[:, 0:10, 5:15] = 1        # touches Y border -> removed
    soma[:, 20:30, 20:30] = 2      # kept
    nuc = np.zeros_like(soma)
    nuc[:, 3:6, 8:11] = 1          # inside the border soma, not itself on the border
    nuc[:, 23:26, 23:26] = 2
    ctx = TileContext("gt", "c", "t", 0, 0, 1024, 1024, 0.31, 0.31, 0.45)
    cfg = {"linking": {"min_containment": 0.5}}
    r = prepare_gt(soma, nuc, ctx, tmp_path, cfg, annot_links={1: 1, 2: 2})
    from pilotbench.io import read_labels

    assert r["n_soma_kept"] == 1 and r["n_pairs"] == 1
    assert read_labels(tmp_path / "nuc_mask.tif").max() == 1


def test_nuclei_in_somata_finds_enclosed_dark_hole():
    from pilotbench.nuclei import SomaNucleusParams, nuclei_in_somata

    z, y, x = np.mgrid[0:12, 0:80, 0:80]
    vox = (0.45, 0.31, 0.31)
    r_soma = np.sqrt(((y - 40) * 0.31) ** 2 + ((x - 40) * 0.31) ** 2)
    soma = np.zeros((12, 80, 80), np.uint16)
    soma[r_soma < 9] = 1                           # 18 µm disc through all planes
    pc = np.full(soma.shape, 100.0)
    pc[soma == 1] = 1000.0
    pc[r_soma < 4] = 300.0                          # 8 µm dark hole: the nucleus
    nuc, diag = nuclei_in_somata(pc, soma, vox, SomaNucleusParams())
    assert diag[0]["status"] == "ok"
    assert 6.5 < diag[0]["max_d_um"] < 9.5
    assert set(np.unique(nuc)) == {0, 1}

    pc_solid = np.where(soma == 1, 1000.0, 100.0)  # no hole: no nucleus
    nuc2, diag2 = nuclei_in_somata(pc_solid + np.random.default_rng(0).normal(0, 5, pc.shape), soma, vox, SomaNucleusParams())
    assert nuc2.max() == 0 and diag2[0]["status"] != "ok"
