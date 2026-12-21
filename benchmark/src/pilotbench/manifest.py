"""Step 1: per-tile metadata manifest and the tile-overlap check, from metadata only.

Implements docs/pilot_benchmark_plan.md §4.1. Pixels are never read: `showinf -nopix`
dumps the OME-XML of each `.oir` tile, `matl.omp2info` supplies grid indices and the
nominal section geometry, and the overlap between grid neighbours is compared with the
soma diameter to judge whether no-stitch deduplication can work.
"""

from __future__ import annotations

import os
import re
import subprocess
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from pathlib import Path

import pandas as pd

from .io import unit_to_um

# Tile files are <key>_G00n_NNNN.oir; the vendor stitch and overview map are excluded
# by this pattern (plan §2: never use Stitch_*.oir).
TILE_RE = re.compile(r"^(?P<key>.+)_(?P<section>G\d{3})_(?P<tile>\d{4})\.oir$")


@dataclass
class TileRecord:
    """One row of `tiles_manifest.csv`: one Bio-Formats series of one tile file.

    Attributes:
        stage_x_um, stage_y_um, stage_z_um: tile origin on the stage in µm; None when no
            source had it. Axis sign relative to image axes is unverified (plan §5).
        stage_source: which fallback produced the X/Y stage position (plan §4.1 step 3):
            `ome_plane`, `ome_stagelabel`, `omp2info_nominal`, or `none`; suffixed
            `+orig_z` when Z came from the original metadata. These `.oir` files carry no
            X/Y stage position at all, so X/Y are the nominal grid (verified 2026-12-21).
        significant_bits: OME `SignificantBits`; tells whether the detector filled 12 or
            16 bits, which the spec assumed but nobody verified (plan §3).
    """

    tile_id: str
    path: str
    section: str
    series_id: int
    size_x: int
    size_y: int
    size_z: int
    size_c: int
    size_t: int
    dtype: str
    significant_bits: int | None
    dx_um: float | None
    dy_um: float | None
    dz_um: float | None
    anisotropy: float | None
    stage_x_um: float | None
    stage_y_um: float | None
    stage_z_um: float | None
    stage_source: str
    x_index: int | None
    y_index: int | None
    channel_names: str
    file_bytes: int


def find_tiles(raw_dir: str | os.PathLike, section: str | None = None) -> list[Path]:
    """List tile `.oir` files in the raw folder, optionally for one section (e.g. "G003")."""
    out = []
    for p in sorted(Path(raw_dir).iterdir()):
        m = TILE_RE.match(p.name)
        if m and (section is None or m["section"] == section):
            out.append(p)
    return out


def run_showinf(tile: Path, out_stem: Path, *, timeout_s: int = 600) -> tuple[str, str]:
    """Run `showinf -nopix -omexml` once on a tile; save and return (OME-XML, original-metadata dump).

    One call gives both: the vendor's original metadata (printed first) and the OME-XML
    (appended by `-omexml`). The original metadata is fallback (b) of plan §4.1 and is the
    only source of the stage Z origin for these `.oir` files: verified on G003_0001, the
    OME-XML has no Plane positions or StageLabel, and the dump has `zPosition` but no X/Y.
    `-no-upgrade` stops bftools from checking the network on every call, which is slow
    and fails on compute nodes without internet.

    Args:
        out_stem: path without suffix; writes `<stem>.ome.xml` and `<stem>.orig.txt`.
    """
    cmd = ["showinf", "-nopix", "-no-upgrade", "-omexml", str(tile)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s, check=True)
    text = proc.stdout
    start = min((i for i in (text.find("<?xml"), text.find("<OME")) if i >= 0), default=-1)
    if start < 0:
        raise RuntimeError(f"showinf printed no OME-XML for {tile}:\n{proc.stderr[-2000:]}")
    xml, dump = text[start:], text[:start]
    out_stem.parent.mkdir(parents=True, exist_ok=True)
    Path(f"{out_stem}.ome.xml").write_text(xml)
    Path(f"{out_stem}.orig.txt").write_text(dump)
    return xml, dump


# Olympus FV original-metadata key for the stack's first-plane stage Z, in µm
# (verified: 6431.995 start, 6444.145 end = 27 x 0.45 µm on G003_0001).
_ORIG_Z_RE = re.compile(r"^acquisitionValue zPosition:\s*([-+0-9.eE]+)", re.M)


def parse_original_z(dump: str) -> float | None:
    """Return the stage Z of the first plane (µm) from the original-metadata dump, or None."""
    m = _ORIG_Z_RE.search(dump)
    return float(m.group(1)) if m else None


def parse_omexml(xml_text: str) -> list[dict]:
    """Extract size, dtype, voxel size, channels and stage position per OME Image.

    Stage position preference (plan §4.1 step 3): the first Plane's PositionX/Y/Z, then the
    Image's StageLabel. The Z of the first plane is the stack origin, which is the `Z0`
    the output contract needs.
    """
    root = ET.fromstring(xml_text)
    rows = []
    for series_id, image in enumerate(root.findall("{*}Image")):
        px = image.find("{*}Pixels")
        get = px.get
        row = {
            "series_id": series_id,
            "size_x": int(get("SizeX")),
            "size_y": int(get("SizeY")),
            "size_z": int(get("SizeZ")),
            "size_c": int(get("SizeC")),
            "size_t": int(get("SizeT")),
            "dtype": get("Type"),
            "significant_bits": int(get("SignificantBits")) if get("SignificantBits") else None,
            "dx_um": unit_to_um(_f(get("PhysicalSizeX")), get("PhysicalSizeXUnit")),
            "dy_um": unit_to_um(_f(get("PhysicalSizeY")), get("PhysicalSizeYUnit")),
            "dz_um": unit_to_um(_f(get("PhysicalSizeZ")), get("PhysicalSizeZUnit")),
            "channel_names": "|".join(
                c.get("Name") or c.get("Fluor") or c.get("ID") or "" for c in px.findall("{*}Channel")
            ),
            "stage_x_um": None,
            "stage_y_um": None,
            "stage_z_um": None,
            "stage_source": "none",
        }
        plane = px.find("{*}Plane")
        if plane is not None and plane.get("PositionX") is not None:
            row["stage_x_um"] = unit_to_um(_f(plane.get("PositionX")), plane.get("PositionXUnit"))
            row["stage_y_um"] = unit_to_um(_f(plane.get("PositionY")), plane.get("PositionYUnit"))
            row["stage_z_um"] = unit_to_um(_f(plane.get("PositionZ")), plane.get("PositionZUnit"))
            if row["stage_x_um"] is not None:
                row["stage_source"] = "ome_plane"
        if row["stage_source"] == "none":
            sl = image.find("{*}StageLabel")
            if sl is not None and sl.get("X") is not None:
                row["stage_x_um"] = unit_to_um(_f(sl.get("X")), sl.get("XUnit"))
                row["stage_y_um"] = unit_to_um(_f(sl.get("Y")), sl.get("YUnit"))
                row["stage_z_um"] = unit_to_um(_f(sl.get("Z")), sl.get("ZUnit"))
                if row["stage_x_um"] is not None:
                    row["stage_source"] = "ome_stagelabel"
        rows.append(row)
    return rows


def _f(text: str | None) -> float | None:
    """Parse an optional XML attribute as float."""
    return None if text in (None, "") else float(text)


@dataclass
class SectionGrid:
    """Nominal mosaic geometry of one section from `matl.omp2info` (plan §4.1 fallback c).

    Attributes:
        area_left_um, area_top_um: stage position of grid cell (0, 0). Stored in the file in
            nm (inferred: `areaWidth` 318198 matches the 1024 x 0.3107 µm field of view).
        area_w_um, area_h_um: field of view per tile in µm.
        overlap_frac: the plan's overlap (10%); the researcher's registration measured ~5%,
            so positions built from it are nominal only.
        index: tile file name -> (xIndex, yIndex).
    """

    area_left_um: float
    area_top_um: float
    area_w_um: float
    area_h_um: float
    overlap_frac: float
    index: dict[str, tuple[int, int]]

    def nominal_xy_um(self, name: str) -> tuple[float, float] | None:
        """Return the nominal stage (x, y) of a tile from its grid index, or None if unknown."""
        if name not in self.index:
            return None
        xi, yi = self.index[name]
        step_x = self.area_w_um * (1 - self.overlap_frac)
        step_y = self.area_h_um * (1 - self.overlap_frac)
        return self.area_left_um + xi * step_x, self.area_top_um + yi * step_y


def parse_omp2info(path: str | os.PathLike) -> list[SectionGrid]:
    """Parse every MosaicROI group in `matl.omp2info` into a `SectionGrid`.

    Uses `matl.omp2info`, never `matl_forVSIimages.omp2info`: the latter names `.vsi`
    files, so its image names would not match the `.oir` tiles (plan §2).
    """
    ns = {"matl": "http://www.olympus.co.jp/hpf/protocol/matl/model/matl"}
    root = ET.parse(path).getroot()
    overlap_el = root.find(".//matl:stage/matl:overlap", ns)
    overlap = float(overlap_el.text) / 100 if overlap_el is not None else 0.0
    grids = []
    for group in root.findall("matl:group", ns):
        info = group.find(".//matl:areaInfo", ns)
        if info is None:
            continue

        def num(tag: str) -> float:
            """Numeric child of areaInfo (nm for positions and sizes)."""
            return float(info.find(f"matl:{tag}", ns).text)

        index = {}
        for area in group.findall(".//matl:area", ns):
            name = area.find("matl:image", ns).text
            index[name] = (int(area.find("matl:xIndex", ns).text), int(area.find("matl:yIndex", ns).text))
        grids.append(
            SectionGrid(
                area_left_um=num("areaLeft") / 1000,
                area_top_um=num("areaTop") / 1000,
                area_w_um=num("areaWidth") / 1000,
                area_h_um=num("areaHeight") / 1000,
                overlap_frac=overlap,
                index=index,
            )
        )
    return grids


def build_records(tile: Path, xml_text: str, grids: list[SectionGrid], orig_dump: str = "") -> list[TileRecord]:
    """Combine OME-XML fields, the original-metadata Z and the omp2info grid into manifest rows.

    `stage_source` describes X/Y. When X/Y come from the nominal grid, Z still comes from
    the original metadata, and the source reads `omp2info_nominal+orig_z`.
    """
    m = TILE_RE.match(tile.name)
    grid = next((g for g in grids if tile.name in g.index), None)
    xi, yi = grid.index[tile.name] if grid else (None, None)
    z_orig = parse_original_z(orig_dump) if orig_dump else None
    records = []
    for row in parse_omexml(xml_text):
        if row["stage_source"] == "none" and grid is not None:
            row["stage_x_um"], row["stage_y_um"] = grid.nominal_xy_um(tile.name)
            row["stage_source"] = "omp2info_nominal"
        if row["stage_z_um"] is None and z_orig is not None:
            row["stage_z_um"] = z_orig
            row["stage_source"] += "+orig_z"
        aniso = row["dz_um"] / row["dx_um"] if row["dz_um"] and row["dx_um"] else None
        records.append(
            TileRecord(
                tile_id=tile.stem,
                path=str(tile),
                section=m["section"] if m else "",
                anisotropy=round(aniso, 4) if aniso else None,
                x_index=xi,
                y_index=yi,
                file_bytes=tile.stat().st_size,
                **row,
            )
        )
    return records


def records_to_frame(records: list[TileRecord]) -> pd.DataFrame:
    """Turn manifest rows into the `tiles_manifest.csv` table."""
    return pd.DataFrame([asdict(r) for r in records])


def overlap_check(manifest: pd.DataFrame, soma_d95_um: float, spec_soma_max_um: float) -> pd.DataFrame:
    """Measure the physical overlap of every pair of grid neighbours.

    overlap_um = tile width in µm − |stage step| along the shared axis. A soma of diameter
    d is guaranteed to be whole in at least one of two neighbours only if overlap ≥ d, so
    each pair is judged against the 95th-percentile soma (from the lab's 2D areas) and
    against the spec's 35 µm. Pairs where a stage position is missing get NaN, not a pass.

    Returns:
        One row per neighbour pair with `axis`, `overlap_um`, `overlap_px`, `stage_source`,
        and boolean `ok_d95` / `ok_spec`.
    """
    df = manifest[manifest["series_id"] == 0].dropna(subset=["x_index", "y_index"])
    by_idx = {(int(r.x_index), int(r.y_index)): r for r in df.itertuples()}
    rows = []
    for (xi, yi), a in by_idx.items():
        for axis, nb in (("x", (xi + 1, yi)), ("y", (xi, yi + 1))):
            b = by_idx.get(nb)
            if b is None:
                continue
            size_px = a.size_x if axis == "x" else a.size_y
            pix_um = a.dx_um if axis == "x" else a.dy_um
            sa = a.stage_x_um if axis == "x" else a.stage_y_um
            sb = b.stage_x_um if axis == "x" else b.stage_y_um
            if None in (sa, sb, pix_um) or pd.isna(sa) or pd.isna(sb):
                ov_um = float("nan")
            else:
                ov_um = size_px * pix_um - abs(sb - sa)
            rows.append(
                {
                    "tile_a": a.tile_id,
                    "tile_b": b.tile_id,
                    "axis": axis,
                    "overlap_um": ov_um,
                    "overlap_px": ov_um / pix_um if pix_um else float("nan"),
                    "stage_source": a.stage_source if a.stage_source == b.stage_source else f"{a.stage_source}|{b.stage_source}",
                    "ok_d95": ov_um >= soma_d95_um,
                    "ok_spec": ov_um >= spec_soma_max_um,
                }
            )
    return pd.DataFrame(rows)
