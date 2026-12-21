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
