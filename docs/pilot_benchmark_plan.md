# Pilot benchmark plan: Purkinje soma and nucleus segmentation, Fiji vs. Cellpose-SAM

Date: 2026-12-21. Status: setup and smoke tests done (section 10); crops, ground truth and full inference not started. **No benchmark result exists.** This document revises a generic task specification ("Lean Pilot Benchmark: ImageJ/Fiji vs. 1 Microscopy VFM") into a plan for this project and for Midway3.

How to read this document:

- **Verified** means measured or read directly from the files, the code, or the cluster.
- **(inferred)** means a guess or an arithmetic consequence of verified numbers that has not itself been measured. Confirm before it drives a design choice.
- **Open** means nobody knows yet; the item is listed in section 9.
- Background is in [onboarding.md](onboarding.md) and [scoping.md](scoping.md). Question IDs such as S7 or D9 refer to scoping.md section 3.

---

## 1. Purpose, scope, and current phase

**Purpose.** A fast go/no-go comparison of two ways to segment Purkinje-cell (PC) somata and nuclei in 3D on raw 40x tiles, and to link each nucleus to its soma: a headless Fiji pipeline on CPU (baseline) and one microscopy foundation model on GPU (challenger). This is a narrow slice of scoping.md decision K5 and phase 3, done per tile without stitching (decision K4a).

**Caveat carried over from scoping.md.** The project hypothesis and readouts are still unknown (S1, S2). This pilot answers "which method segments PC somata and nuclei better on this data", not "is this the right measurement".

| In scope | Out of scope (not built, not evaluated) |
|---|---|
| 3D instance masks of PC somata (PC-marker channel) | Stitching of raw pixels; any use of `Stitch_*.oir` |
| 3D instance masks of nuclei (DAPI channel) | Shading correction (BaSiC) |
| Soma–nucleus linking inside each crop | Layer and region outlines (PC band, molecular layer, white matter) |
| Tile manifest and a measured tile-overlap check | Channel 3 (identity disputed) and aggregates; channel 4 (VGLUT2) |
| Detection F1, linked-pair score, runtime projection, decision | Dendrites, synapses, statistics by genotype or age |
| | Production orchestration, multi-GPU scheduling, cross-tile deduplication (described in section 4.1, not built) |

**Current phase: setup and smoke tests only.** Allowed now: create the environment, install packages and Fiji plugins, and run one small job per step to prove that it executes. Not allowed yet: inference on the held-out test crops, parameter tuning, or any accuracy or speed claim. A smoke test is defined per step in section 4. Timings from smoke tests include first-run costs (weight download, JVM start, cold file cache) and are not to be used in the projection.

---

## 2. Inputs (the placeholders of the original spec, filled in)

| Item | Value | Status |
|---|---|---|
| Raw acquisition path | `/scratch/midway3/mehta5/40x_2410_2414_5637_7474/40x_2410_2414_5637_7474_Cycle/` | Verified |
| Extension | `.oir`. The files are not misnamed `.ori`; no symlink or rename is needed | Verified |
| Tile file name | `40x_2410_2414_5637_7474_A01_G00n_NNNN.oir` (n = section, NNNN = tile) | Verified |
| What is on Midway3 | One slide, partial: G001 21 of 77 tiles, G003 98 of 98 tiles, G002 and G004 absent | Verified |
| Pilot section | G003 (complete). G001 may supply one extra crop from a second animal | Choice; "one section = one mouse" is (inferred) |
| Companion files | `matl.omp2info` (acquisition plan); `matl_forVSIimages.omp2info` (same content with `.vsi` in place of `.oir` in the 353 image names; do not use). Both describe a whole imaging **session**: four groups G001–G004, at stage X ≈ −44, −14, +11, +47 mm, about 95 mm apart, so on different slides (researcher: the map files include other slides imaged in the same session). This folder holds all 98 G003 tiles and only 21 of 77 G001 tiles. `Map_A01.oir` (overview; Bio-Formats 8.1.1 cannot open it: zero-size pixels error); `Stitch_A01_G003.oir` (vendor stitch, 32.7 GB, misread by Bio-Formats; never use) | Verified |
| Other files in the raw folder | `*_C1_sum_pixels.csv`, written by the researcher's macro 1 next to 20 of the G001 tiles. **The raw folder is read-only for this pilot** | Verified |
| Tile dimensions | 1024 x 1024 px, 28 z-planes, 4 channels, 16-bit container, ~255 MB | Verified (Bio-Formats 8.1.1 in Fiji, one tile) |
| Voxel size | dx = dy = 0.3107 µm, dz = 0.45 µm | Verified (all 98 G003 tiles, step 1 manifest) |
| Field of view, depth | ~318 µm; 28 planes span 27 x 0.45 = 12.2 µm centre to centre (12.6 µm counting plane thickness) | (inferred) from the above |
| Anisotropy | dz / dx = 0.45 / 0.3107 = 1.45 | (inferred) from the above |
| Nucleus channel | C1, 0-based index 0, DAPI | Verified from metadata |
| Soma channel | C2, 0-based index 1, Alexa 488, PC marker | Role verified in code; "calbindin" is (inferred) (S3) |
| C3, C4 | Not used | Out of scope |
| Soma diameter | Median 16.6 µm (53 px); 5–95% range 11.8–24.2 µm (38–78 px). Equivalent-circle diameters computed from the hand-checked 2D areas (median 216 µm², 5–95% 110–459 µm², 4,149 PCs) | Areas verified as cited in a macro (`all_PCs.csv` is missing, D8); diameters (inferred) |
| Nucleus diameter | 8–10 µm (26–32 px) as a starting value | (inferred); Open (Q3) |
| Bit depth actually used | **Not 12-bit.** On the smoke crop (G003_0050), the PC-marker channel reaches 65,535 (p99 13,376) and DAPI reaches 16,233 (p99 1,862). OME `SignificantBits` = 16 on all 98 G003 tiles. A small fraction of PC-marker voxels (~1e-6) sits at the 16-bit ceiling | Verified on one crop (2026-12-21); re-check on every pilot crop |
| Tile overlap | Metadata: 10% (nominal grid: 31.8 µm, 102 px). Researcher's registration: step 972.6 / 975.5 px, so overlap ≈ 48–51 px ≈ 15–16 µm (~5%) | Both verified as stated; they disagree. **The `.oir` files hold no X/Y stage position** (not in the OME-XML, not in the original metadata), so step 1 cannot measure the overlap from metadata (section 4.1) |
| GPU node | `midway3-0282`: 4 x Quadro RTX 6000 24 GB (Turing), 48 cores (2 x Xeon Gold 6248R), 180 GB RAM usable by Slurm | Verified (scontrol) |
| CPU nodes | `amd` partition: 128 cores, ~250 GB RAM per node, no GPU | Verified (sinfo) |
| Allowed hardware | Only `midway3-0282` or the `amd` partition | User constraint |
| Foundation model | Cellpose 4.2.1.1 with `cpsam_v2`, the library default and the spec's choice. The same Hugging Face repo (`mouseland/cellpose-sam`) also ships `cpsam` (v1), `cpdino` and `cpdino-vitb`. Weights are cached under `/project`. micro-sam is the fallback (not installed). Exact versions in `benchmark/env/requirements.lock.txt` | Installed; `cpsam` v1 smoke-tested, then `cpsam_v2` (section 10) |
| Output directory | `/scratch/midway3/mehta5/confocal_pilot/` | Choice |
| Code | `benchmark/` in this repository (section 6.1) | Built; smoke-tested |

---

## 3. Changes from the original spec

Where a measured fact contradicts the spec, the fact wins.

| Original spec | Revised | Reason |
|---|---|---|
| "125 GB dataset" | No fixed size. One tile ≈ 255 MB; G003 (one section/slide) = 98 tiles ≈ 25 GB; one imaging session (4 slides) = 353 tiles ≈ 90 GB; project ≈ 80 TB | 125 GB matches nothing measured. Tile counts are verified from `matl.omp2info` (77 + 75 + 98 + 103) |
| "125 GB runtime projection" | Projection is a function of tile count, reported for (i) one section, 98 tiles (G003), (ii) one imaging session, 353 tiles, and (iii) ~314,000 tiles | (ii) assumes all 80 TB is raw tiles, which is (inferred) (D1) |
| Soma diameter 25–35 µm | 16.6 µm median, 11.8–24.2 µm 5–95% | From the lab's own hand-checked areas. These are 2D cross-sections, so the true 3D diameter may be larger; the spec's range is still likely too large (Q2) |
| Overlap check "confirms" no-stitch deduplication (overlap > 35 µm) | **It fails on the measured step.** The nominal grid gives 31.8 µm: that passes against the 24.2 µm 95th-percentile soma and fails against the spec's 35 µm. The researcher's measured 15–16 µm fails both. Metadata cannot settle which is true | See section 4.1 for the consequence |
| 12-bit data, values 0–4095 | Bit depth is measured, not assumed. Data stay uint16 and are never rescaled to 8-bit | The researcher's thresholds (2000; 3000 and up; 16000–24000) were chosen on cellSens 16-bit exports, which suggests values above 4095 at least in exports |
| "Full Purkinje Z-thickness" | All 28 planes | The stack (~12.5 µm) is thinner than a soma (~17 µm), so there is no sub-range to choose |
| Remove X/Y border-touching somata | Same, and never remove Z-touching objects; flag them with `touches_z` | Most somata touch the top or bottom plane. Removing them would remove nearly everything |
| `bftools` (`showinf`, `bfconvert`) assumed available | bftools 8.1.1 (same Bio-Formats as Fiji) from the GitHub release, under `tools/bftools` | Not on PATH on Midway3, and downloads.openmicroscopy.org is unreachable from the cluster (verified) |
| 3D ImageJ Suite or MorphoLibJ assumed available | Installed into a user copy of Fiji through update sites | The shared `fiji` module has neither (verified). It has only 3D Objects Counter |
| "Cellpose 4.2+ cpsam_v2 (academic/CC-BY-NC)" | Cellpose 4.2.1.1 with `cpsam_v2`, as the spec said. Licence: the weights repo is tagged BSD-3-Clause, not CC-BY-NC | Verified after install: `cpsam_v2` is in `cellpose.models.MODEL_NAMES` and is the default `pretrained_model`. Licence from the Hugging Face model tag (2026-12-21) |
| One Linux node with N GPUs and CPU cores | Fiji on `amd` (128 cores), Cellpose on `midway3-0282` (1 of 4 GPUs) | Hardware constraint. The two methods run on different nodes, so the comparison is in node-hours (section 4.4) |
| "Running faster on CPU" | Fewer projected node-hours for one section (G003, 98 tiles) on the allowed hardware | The original wording had no unit |
| Held-out test crops "with manually annotated 3D ground truth" | No 3D ground truth exists. Annotation is a budgeted task (section 7) and blocks steps 3–4 on the test crops | The 4,149 PCs are 2D and their file is missing (D8, D9) |
| Nuclei as one class | Scored only for nuclei that belong to PC somata | DAPI stains every nucleus. The granular layer next to the PC band is dense with small nuclei; annotating and scoring all of them is not the question and is not affordable (Q4) |
| Standard vs. Hard buckets; nothing on biological groups | Buckets kept. Genotype and age balance cannot be tested | Only one section (G003, one slide, genotype unknown) is complete on Midway3, plus 21 of 77 G001 tiles |

---

## 4. The four steps

All commands live in `benchmark/README.md`. Outputs go under `/scratch/midway3/mehta5/confocal_pilot/`. The sub-folder names below are proposed; if the code in `benchmark/` differs, the code and `config/pilot.yaml` are authoritative.

### 4.1 Step 1: metadata manifest and overlap check

| | |
|---|---|
| Purpose | One table describing every G003 tile, and a measured answer to "is the tile overlap larger than a soma?" |
| Inputs | G003 `.oir` tiles (read-only); `matl.omp2info` |
| Code | `scripts/01_manifest.py`, `src/pilotbench/manifest.py` |
| Outputs | `manifest/omexml/<tile_id>.ome.xml` (raw `showinf` output, kept); `manifest/tiles_manifest.csv`; `manifest/overlap_check.csv` |
| Runs on | `amd` |

**Method.**

1. For each tile run `showinf -nopix -no-upgrade -omexml <tile>.oir` (not `-omexml-only`: the original-metadata dump is needed for the Z position) and save the XML.
2. Parse into `tiles_manifest.csv`: `tile_id`, `path`, `section`, `series_id`, `size_x/y/z/c/t`, `dtype`, `significant_bits`, `dx_um`, `dy_um`, `dz_um`, `anisotropy`, `stage_x_um`, `stage_y_um`, `stage_z_um`, `stage_source`, `x_index`, `y_index`, `channel_names`, `file_bytes`.
3. Stage position, in order of preference, with the source recorded in `stage_source`:
   - a. `Plane PositionX/Y/Z` or `StageLabel` in the OME-XML. **Checked: absent** on all 98 G003 tiles.
   - b. The full `showinf -nopix` original-metadata dump. **Checked: Z only** (`acquisitionValue zPosition`, e.g. 6431.995 µm on G003_0001, and the stack end 12.15 µm higher). No X/Y. Step 1 uses it for `stage_z_um`.
   - c. `matl.omp2info`: per-section `areaLeft` / `areaTop` / `areaWidth` plus each tile's `xIndex` / `yIndex`. Verified present; `areaWidth` is 318198, which matches the 318 µm field of view if the unit is nm (inferred). This gives a nominal grid only, built on the 10% overlap that the registration contradicts.
   - d. The researcher's measured step (972.6 / 975.5 px). Warn loudly if the script falls back to c or d.
4. Overlap check. For every pair of grid neighbours: `overlap_um = tile_width_um − |stage step|`. Write one row per pair to `overlap_check.csv` and compare the minimum against (i) the 95th-percentile soma diameter from `config/pilot.yaml` (24.2 µm) and (ii) the spec's 35 µm. Print PASS or FAIL. A FAIL is a finding to report, not an error that stops the pilot.

**Result (2026-12-21) and its consequence (not built in this pilot).** All 98 G003 tiles fell back to (c) + (b): `stage_source = omp2info_nominal+orig_z`. The nominal grid gives 31.8 µm everywhere, which only restates the metadata's 10%. The researcher's measured step gives 15–16 µm and fails against both soma sizes. The true overlap can be settled only from the images: a registration of a few neighbour pairs, or the researcher's registration output. If the overlap is ~16 µm, as the registration says, the check fails. A soma cut by a tile edge is then not guaranteed to be complete in the neighbouring tile, and "drop border-touching somata, keep the complete copy from the neighbour" does not work on its own. Rough size of the problem (inferred, from the 2D diameters and a ~302 µm step): a soma of diameter d is incomplete in both tiles when its centre falls in a strip of width d − overlap, so about 0.4% of median-size somata and about 3% of 95th-percentile somata per axis. The loss is small but biased toward large somata. The later tile-level design therefore needs:

- border-touching somata kept and flagged as partial, not deleted;
- an ownership rule: among copies of one soma in neighbouring tiles (matched by global centroid within about one soma radius), keep the copy whose centroid is farthest from its tile edge (`edge_dist_px`);
- a partial-soma flag on kept objects that touch a tile edge, so that size readouts can exclude them while counts keep them.

The output contract in section 5 already carries the columns this needs. The pilot crops themselves still drop X/Y border-touching objects, as the spec says, because a crop edge is artificial.

**Smoke test (run now).** `showinf` on one G003 tile; parse it; print the manifest row. Success: 1024 x 1024 x 28, 4 channels, uint16, dx = dy = 0.3107, dz = 0.45 (the values verified in Fiji), and an explicit statement of whether stage X/Y/Z were found and of `significant_bits`. Also report the Bio-Formats version of the installed `bftools` next to Fiji's 8.1.1.

**Deferred.** Nothing needs ground truth. The full 98-tile manifest and the overlap check can run as soon as the smoke test passes; they read metadata only.

### 4.2 Step 2: pilot crops

| | |
|---|---|
| Purpose | 6–8 small 3D sub-volumes for tuning and testing, without converting whole tiles |
| Inputs | `tiles_manifest.csv`; the crop list in `config/pilot.yaml` (`crop_id`, `tile_id`, `series_id`, `x0`, `y0`, `w`, `h`, `bucket`, `split`) |
| Code | `scripts/02_extract_crops.py`, `src/pilotbench/crops.py` |
| Outputs | `crops/<crop_id>/image.ome.tiff` (512 x 512 x 28, all four channels kept, uint16); `crops/crops_manifest.csv`; `crops/intensity_stats.csv`; the generated `bfconvert` command file |
| Runs on | `amd` |

**Method.**

1. Choosing crops needs someone to look at the tissue. Make a low-cost preview of G003 (for example a maximum projection of the PC-marker channel per tile) and pick crop corners by eye. Record them in `config/pilot.yaml`; never pick crops after seeing segmentation results.
2. Two buckets:
   - **Standard** (3–4 crops): bright, well-separated somata along a straight stretch of PC layer.
   - **Hard** (3–4 crops): densely packed somata at lobule curves, or dim somata. The spec's "deep-Z" case hardly applies to a 12.5 µm stack.
3. Split: 2–3 tuning crops, 4–5 held-out test crops. Tuning and test crops come from different tiles. They cannot come from different animals within G003; see section 7.
4. Extract with `bfconvert -series <s> -crop x0,y0,512,512` (all 28 planes, all four channels; the methods read channels 0 and 1) to OME-TIFF. Verify that voxel sizes survive in the OME-TIFF header.
5. Intensity statistics per crop and channel, written to `intensity_stats.csv`: min, max, percentiles (0.1, 1, 50, 99, 99.9), fraction of saturated voxels, and the highest bit set. **No Fiji threshold or background value is fixed before this table exists.**
6. A 512 x 512 crop is 159 µm wide and holds only a handful of 24 µm somata once border-touching ones are removed. Record the number of surviving ground-truth somata per crop; if it is too low, enlarge the crops rather than add more of them.

**Smoke test (run now).** Extract one tuning crop from one tile. Success: the file opens in Python (`tifffile`) with shape 28 x 2 x 512 x 512 (or the documented axis order), dtype uint16, dx/dy/dz as in the manifest, non-constant pixel values, and one row in `intensity_stats.csv`. Check that nothing was written into the raw folder.

**Deferred.** Final choice of the 6–8 crops (needs the preview and, ideally, the researcher's eye).

### 4.3 Step 3: head-to-head run

Both methods read the same `image.ome.tiff` and write the outputs of section 5. Each run logs wall-clock time including I/O, peak host RAM (`/usr/bin/time -v` and `sacct` MaxRSS), and for the GPU run peak VRAM (`torch.cuda.max_memory_allocated` plus an `nvidia-smi` sample).

**3a. Baseline: headless Fiji on CPU.** Code: `scripts/03a_fiji_segment.ijm`, driven by `scripts/03a_run_fiji.py`. Runs on `amd`. Launched as `fiji --headless --console -macro ...` from the user Fiji copy (section 6.3).

| Stage | Soma (PC-marker channel) | Nucleus (DAPI channel) |
|---|---|---|
| Background | Rolling-ball subtraction; radius tied to soma size in px (start near the 95th-percentile diameter, ~78 px) | Same, radius tied to nucleus size |
| Smoothing | 3D Gaussian or median, small sigma scaled by the anisotropy | Same |
| Threshold | Automatic (Otsu, Li, or similar) or local, computed on the measured uint16 range. No absolute value copied from the old macros | Same |
| Split touching objects | Distance-transform watershed in 3D (MorphoLibJ "Distance Transform Watershed 3D", or the 3D ImageJ Suite seeded watershed) | Same |
| Filter | None inside Fiji: the volume filter is part of the common post-processing below | Same |
| Export | uint16 label TIFF | uint16 label TIFF |

All parameters are tuned on the tuning crops only and then frozen in `config/pilot.yaml` before the test crops are touched.

**3b. Challenger: Cellpose-SAM on one GPU.** Code: `scripts/03b_vfm_segment.py`. Runs on `midway3-0282`, one RTX 6000.

- Two separate model runs per crop: **somata** from [PC marker, DAPI]; **nuclei** from DAPI alone. Cellpose-SAM models (`cpsam`, `cpsam_v2`) accept up to three channels and were trained to be insensitive to channel order (as described for `cpsam`; assumed for v2). Passing both channels for somata is a design choice to check on the tuning crops (does adding DAPI help or hurt?).
- Zero-shot `do_3D=True` first, with `anisotropy = 1.45`.
- Diameter in px = diameter in µm / 0.3107: soma 16.6 µm → 53 px; nucleus 8–10 µm → 26–32 px (inferred). `cpsam` was trained so that a diameter is often unnecessary; run with and without on the tuning crops and record exactly what was passed.
- `use_bfloat16=False`, as the spec requires for Turing GPUs. Confirm that the installed version has this argument and record the setting.
- Fallback only if zero-shot fails on the Hard bucket or is too slow per tile: `do_3D=False` with `stitch_threshold=0.25`, or few-shot fine-tuning on the tuning crops. Any fine-tuning is reported as a separate method, not folded into "zero-shot".
- Model and licence: `cpsam_v2` (Cellpose 4.2.1.1 default). The Hugging Face repo `mouseland/cellpose-sam` holding `cpsam`, `cpsam_v2`, `cpdino` and `cpdino-vitb` is tagged `license: bsd-3-clause` (checked 2026-12-21), not the CC-BY-NC the spec stated. Cellpose code is BSD as well. Re-check the model card before publication. micro-sam stays the fallback.

**Common post-processing** (`src/pilotbench/linking.py`, `runner.finalize`), identical for both methods:

0. Volume filter: delete objects outside `postproc.soma_vol_um3` / `postproc.nuc_vol_um3` (config). Applied to every method's raw output, so a size prior is not one pipeline's advantage. Not applied to ground truth.
1. Remove objects that touch the crop's X or Y border. Keep objects that touch the first or last z-plane and set `touches_z`.
2. Link each nucleus to the soma that contains most of its voxels. Accept the link only above a minimum containment fraction (config; start at 0.5). If a soma receives more than one nucleus, keep the largest overlap and record the count.
3. A soma with no nucleus is a valid row (`nucleus_id = 0`): in a 12.5 µm stack the nucleus can lie outside the imaged depth.

Ground truth goes through `scripts/prepare_gt.py` (`runner.prepare_gt`): the same X/Y border rule, then only nuclei linked to a kept soma are kept, with the annotator's links used as given. Otherwise a nucleus whose soma was removed at the border would be a false negative no method could match. `04_evaluate.py` refuses ground truth that touches the X/Y border.

**Timing boundaries.** Both timers start before any input is read and include start-up: JVM start for Fiji, model load for Cellpose (also logged alone as `model_load_s`). Both read the crop with the same Python reader. `runtime.json` records CPU-seconds and `cpus_used` = CPU-seconds / wall, so the projection packs Fiji jobs by measured use rather than the Slurm allocation. Results are written under `results/<method>/`, where the Cellpose method name is the model plus variant (`cpsam_v2`, or `cpsam_v2-<variant>` for a zero-shot variant from `cellpose.variants`, including 2D + stitch), so runs with different settings never overwrite each other.

**One full tile per method.** Time each method once on a whole 1024 x 1024 x 28 tile as well. This needs no ground truth and is what the projection in step 4 uses; multiplying crop times by four would misstate I/O, tiling, and memory.

**Smoke test (run now).** Run each pipeline once on **one tuning crop**:

- Fiji: the macro finishes headless on `amd`, both plugins load, and `soma_mask.tif` and `nuc_mask.tif` are written as uint16 with the crop's shape.
- Cellpose: on `midway3-0282`, `torch.cuda.is_available()` is true on the RTX 6000, the weights download into the project cache (not into home), and both masks are written.
- For both: `links.csv` and `runtime.json` are written with the columns of section 5.

Success means "it executes and writes well-formed files". The masks may be poor; parameters are defaults. No timing from this run is used.

**Deferred until ground truth exists.** Parameter tuning beyond defaults (needs at least the tuning-crop annotations), all runs on the test crops, and the full-tile timing (run it once parameters are frozen).

### 4.4 Step 4: evaluation and decision

| | |
|---|---|
| Purpose | The few numbers the decision needs, from one script |
| Inputs | Ground truth and both methods' outputs for the 4–5 test crops; full-tile timings |
| Code | `scripts/04_evaluate.py`, `src/pilotbench/metrics.py` |
| Outputs | `eval/metrics_per_crop.csv`; `eval/metrics_summary.csv` (overall, Standard, Hard); `eval/runtime_projection.csv`; `eval/decision.md` |
| Runs on | `amd` |

**Metrics.**

- **Detection F1 at IoU ≥ 0.5**, 3D, one-to-one matching, for somata and for nuclei separately. Report true positives, false positives, and false negatives as counts, not just F1.
- **Nuclei are scored as PC nuclei only**: ground truth holds the nuclei inside annotated somata, and predicted nuclei are scored only if their centroid lies within a ground-truth soma (slightly dilated). This keeps the nucleus score independent of each method's own soma mask and ignores granule-cell nuclei. Design choice; see Q4.
- **Linked JTPR** (joint true-positive rate) = correctly recovered ground-truth pairs / all ground-truth pairs. A pair is correct only if the soma matches, the nucleus matches, and the predicted parent is the right soma.
- 3D volumes are truncated by the section, so volume agreement is not a pilot metric.

**Runtime projection.** For N tiles, with t = seconds per full tile including I/O:

- Fiji: node-hours = N x t_fiji / k / 3600, where k = tiles run at once on one `amd` node = min(128 / ceil(measured CPUs per job), 250 GB / peak RAM per job). The Fiji smoke job was allocated 8 CPUs but kept 1.15 busy; packing by the allocation would have overstated Fiji's node-hours about 7x.
- Cellpose: node-hours = N x t_vfm / 4 / 3600 on `midway3-0282` (4 GPUs), plus peak VRAM against the 24 GB limit.
- Report for N = 98 (one section, G003), N = 353 (one imaging session, four slides) and N ≈ 314,000 (80 TB / 255 MB, (inferred)). Also give wall-clock hours for one section on one node of each kind. Both projections are linear in N, so the speed half of the decision does not depend on which N is used; N only changes the reported hours.
- The two methods run on different nodes, so node-hours are not identical units. If a same-node comparison is wanted, the Fiji baseline can also be timed on the 48 cores of `midway3-0282`.

**Decision rule.** Choose headless Fiji if its linked JTPR on the **Hard** bucket is within 5 percentage points of Cellpose's **and** its projected node-hours for one section are lower. Otherwise continue with Cellpose, and only then build the multi-GPU and cross-tile deduplication pipeline. The spec wrote "~5%" without saying absolute or relative; absolute points are used here, inclusive, compared as exact fractions of pair counts (with ~20 pairs a gap of exactly 5 points is common, and float arithmetic flipped it).

This rule is a go/no-go heuristic. With 4–5 test crops and a few somata per crop, a 5-point difference is well inside sampling noise: at 20 pairs the Wilson 95% interval is about ±17 points, and ±5 needs about 250 pairs per bucket. The report gives counts and an interval, and makes no significance claim; the interval pools pairs across crops as if independent, so it is optimistic. The rule is recall-only (false-positive somata never enter JTPR) and a noisy tie goes to Fiji, so soma precision should be read alongside it (open question Q14). The rule means nothing until ground truth exists.

**Smoke test (run now).** Run `04_evaluate.py` on synthetic label volumes with a known answer (for example, a copy of a mask with one object deleted and one link swapped) and check that F1 and JTPR come out as computed by hand. The output must be labelled as synthetic. **No result is to be written for real data until the test crops are annotated. Do not fabricate numbers.**

---

## 5. Per-crop output contract

One folder per method and crop: `results/<method>/<crop_id>/`, with `method` in {`fiji`, `cpsam`}; ground truth uses the same layout under `gt/<crop_id>/`.

| File | Content |
|---|---|
| `soma_mask.tif` | uint16 3D label image, same shape as the crop (Z, Y, X); 0 = background; X/Y border-touching somata removed |
| `nuc_mask.tif` | uint16 3D label image; all detected nuclei, X/Y border-touching ones removed |
| `links.csv` | One row per soma (and its linked nucleus, if any); columns below |
| `runtime.json` | Wall-clock seconds with I/O, peak host RAM, peak VRAM (GPU run), node name, core and GPU count, software and model versions, every parameter passed |

Columns of `links.csv`:

| Column | Meaning |
|---|---|
| `method`, `crop_id`, `tile_id` | Which method, crop, and source tile |
| `soma_id`, `nucleus_id` | Label values in the two masks; `nucleus_id = 0` if no nucleus was linked |
| `containment_frac`, `n_nuclei_in_soma` | Fraction of the nucleus inside the soma; number of candidate nuclei |
| `soma_cx_um`, `soma_cy_um`, `soma_cz_um` and `nuc_c*_um` | Local centroids, µm from the tile origin (crop offset already added) |
| `soma_gx_um`, `soma_gy_um`, `soma_gz_um` and `nuc_g*_um` | Global centroids, µm = stage origin + local centroid |
| `edge_dist_px` | Distance in px from the soma centroid to the nearest X/Y edge of the **tile** |
| `soma_vol_vox`, `nuc_vol_vox` | Voxel counts (truncated volumes; see section 7) |
| `touches_z` | True if the soma touches the first or last z-plane |
| `crop_x0_px`, `crop_y0_px` | Crop offset inside the tile |
| `X0_um`, `Y0_um`, `Z0_um`, `stage_source` | Stage origin of the tile and where it came from (section 4.1) |
| `dx_um`, `dy_um`, `dz_um` | Voxel sizes |

The sign and direction of the stage axes relative to image axes are not verified. Until they are, global centroids are provisional; nothing in the pilot metrics depends on them.

---

## 6. Environment and resources

### 6.1 Code layout (in this repository)

```
benchmark/
  README.md                     copy-paste commands per step
  config/pilot.yaml             paths, channels, voxel sizes, diameters, crop list
  env/create_env.sh             mamba env .confocal (python 3.12, openjdk 21) + pinned pip layer
  env/requirements*.txt, environment.lock.yml   pins and resolved versions
  env/_hpc_env.sh               sourced by every sbatch script; guards CONDA_PREFIX; sets caches
  env/setup_tools.sh            bftools 8.1.1 + user Fiji copy with IJPB-plugins and 3D ImageJ Suite
  src/pilotbench/               manifest.py, crops.py, linking.py, metrics.py, io.py, runner.py, synthetic.py
  scripts/01_manifest.py        showinf OME-XML -> tiles_manifest.csv + overlap check
  scripts/02_extract_crops.py   writes and runs bfconvert -series -crop commands from config
  scripts/03a_fiji_segment.ijm, 03a_run_fiji.py    CPU baseline
  scripts/03b_vfm_segment.py    Cellpose GPU challenger
  scripts/04_evaluate.py        F1, linked JTPR, runtime projection, decision
  slurm/*.sbatch                one per step; smoke variants
```

### 6.2 Python environment

- Built with mamba, following `L2LGWAS_DFE/.flowdfe`: `benchmark/env/create_env.sh` runs `mamba create --prefix /project/rcc/mehta5/Confocal/.confocal python=3.12 openjdk=21` and then pip-installs `env/requirements.txt`. Every job sources `benchmark/env/_hpc_env.sh`, which stops with an error if `CONDA_PREFIX` is not `.confocal`; `gpu` adds `cuda/12.6`.
- Resolved versions (verified 2026-12-21; full lists in `env/requirements.lock.txt` and `env/environment.lock.yml`): Python 3.12.16, torch 2.14.1+cu126, torchvision 0.29.1+cu126, cellpose 4.2.1.1, numpy 2.5.5, scikit-image 0.26.0, tifffile 2026.12.12. torchvision must be pinned to the +cu126 build: the PyPI wheel fails to load against this torch (`operator torchvision::nms does not exist`).
- **Home quota is nearly full (verified by the user).** Every cache goes under `/project` or `/scratch`, set in `_hpc_env.sh`: conda package cache, pip cache, model weights (Cellpose, torch, Hugging Face), and the general cache directory. The smoke tests check that nothing new appears in home.
- Turing support: verified. On midway3-0282 (driver 580.178.04) torch reports compute capability 7.5, and `sm_75` is in its arch list.

### 6.3 Fiji

- Shared module `fiji/20260307-1417`: runs headless, Bio-Formats 8.1.1, has 3D Objects Counter. Verified. It lacks MorphoLibJ and the 3D ImageJ Suite (`mcib3d`). Verified.
- `env/setup_tools.sh` copies the shared Fiji to `tools/Fiji` and enables the IJPB-plugins and 3D ImageJ Suite update sites. Installed (verified): MorphoLibJ 1.6.5, mcib3d 4.1.8, ImageJ 2.16.0/1.54p, Java 1.8.0_452, Bio-Formats 8.1.1. The updater also refreshed the copy's core jars, so the copy is no longer identical to the module.
- Launch with `ImageJ-linux64`. The newer `fiji-linux-x64` launcher needs glibc 2.34, and EL8 has 2.28.
- Headless behaviour (verified): MorphoLibJ "Distance Transform Watershed 3D" and "Label Size Filtering" run with `--headless`. Three workarounds are in place:
  - The Bio-Formats Importer returns no image, so the driver writes one calibrated uint16 ImageJ stack per channel with the same Python reader Cellpose uses.
  - `run("Quit")` left the JVM alive for 55 min, so the macro ends with `System.exit(0)`.
  - Label Size Filtering writes 32-bit float labels, which the reader casts to integers after a check.

### 6.4 Slurm

| Work | Where | Flags |
|---|---|---|
| Cellpose (step 3b) | `midway3-0282` | `--account=rcc-staff --partition=gpu --reservation=mehta5_206 --nodelist=midway3-0282 --gres=gpu:1`. The reservation (users mehta5, ndtrung) is flagged MAINT, so jobs without `--reservation` will not start there. Verified |
| Manifest, crops, Fiji, evaluation (steps 1, 2, 3a, 4) | `amd` | `--account=rcc-staff --partition=amd`. That this account is valid on `amd` is (inferred); the first smoke job confirms it |
| Optional same-node Fiji timing | `midway3-0282`, CPU only | As the first row, without `--gres` |

No job may be sent to any other partition or node. Smoke jobs ask for small resources (a few cores, tens of GB, under an hour); real sizes are set after the smoke tests report peak RAM.

---

## 7. Annotation plan and limitations

**There is no 3D ground truth.** The 4,149 hand-checked PCs are 2D areas on other images, and the file is missing (D8, D9). Steps 3 and 4 on test crops cannot start without new annotation.

| Item | Plan |
|---|---|
| What to annotate | 4–5 test crops (512 x 512 x 28), two classes each: every PC soma, and the nucleus of each annotated soma, plus the soma–nucleus link table. Tuning crops need lighter annotation, enough to tune by |
| Tool | napari, with micro-sam assisted annotation as the default. Where it runs (Midway3 through Open OnDemand or a desktop) is Open (E9) |
| Avoiding bias | Correcting one method's output favours that method. Start from a neutral source (micro-sam prompts or manual drawing), which is neither benchmarked method. If correction of model output is used to save time, show the annotator both methods' outputs and say so in the report |
| Ceiling | A second annotator labels one test crop independently. Score the two humans against each other with the same script |
| Who and how long | Open (E8). Time per crop is unknown; measure it on the first tuning crop before committing to 4–5. A working guess of a few hours per crop for both classes is (inferred), not measured |
| Storage | Annotations are human work and cannot be regenerated. Keep them under `/project`, versioned, not only on scratch (scratch is purged) |

**Limitations of this pilot.**

- **Genotype and age balance cannot be tested.** One slide with 4 mice of unknown genotype is on Midway3, and the pilot uses mainly one section. The main bias risk in scoping.md section 7.2 (the PC marker dimming in mutants, so a threshold method undercounts exactly where it matters) is not examined here. A Fiji "win" in this pilot does not clear that risk.
- Tuning and test crops come from the same section, so the test is not held out by animal.
- Sample size is tens of somata, not thousands. The decision is a heuristic.
- The stack is thinner than a soma. Every 3D soma volume is a truncated volume, which limits 3D volume as a readout and makes "3D segmentation" closer to a thick 2D problem (S7).
- Somata without a nucleus in the section are expected, so the linked-pair score covers only the somata that have one.
- Per-tile, unstitched, and without shading correction: brightness falls off toward tile edges, which affects threshold methods more.

---

## 8. Risks specific to this pilot

| Risk | Consequence | Mitigation |
|---|---|---|
| Stage positions missing from the OME-XML | Overlap check rests on a nominal grid or on the researcher's registration | Fallback chain in section 4.1; `stage_source` recorded; warn |
| Overlap (~16 µm) smaller than a soma | Simple no-stitch deduplication loses or double-counts edge somata, biased toward large ones | Measure in step 1; ownership rule and partial flag later (section 4.1) |
| `bftools` from conda bundles a different Bio-Formats than Fiji's 8.1.1 | `.oir` read differently by the two tools | Smoke test compares dimensions and voxel sizes; both methods read the same extracted OME-TIFF, so the comparison stays fair |
| MorphoLibJ or 3D Suite commands need a display | Baseline cannot run headless (no `xvfb-run`) | Tested in the Fiji smoke test; fall back to the other plugin or to scripted calls |
| Thresholds set before intensities are measured | Baseline tuned for a 12-bit range the data may not have | `intensity_stats.csv` first; automatic thresholds |
| Annotation made by correcting one method's output | Benchmark favours that method | Neutral start; second annotator on one crop |
| Too few somata per crop after border removal | Metrics dominated by noise | Count per crop in step 2; enlarge crops |
| DAPI nuclei of granule cells flood the nucleus class | Nucleus F1 measures the wrong cells; annotation cost explodes | Score PC nuclei only (section 4.4); confirm with the researcher (Q4) |
| Smoke-test timings quoted as results | False speed claims | Timings used only from full-tile runs with frozen parameters |
| Home quota exhausted by caches or weights | Installs and jobs fail | Caches under `/project` or `/scratch`; checked in smoke tests |
| Reservation `mehta5_206` ends or changes | GPU jobs stop starting | Check `scontrol show res` before each GPU session |
| Outputs on scratch are purged | Loss of crops, masks, annotations | Annotations and final tables copied to `/project`; crops are reproducible from config |
| Writes into the raw folder | Raw data altered (macro 1 already did this) | All outputs under `confocal_pilot/`; smoke tests check the raw folder is unchanged |
| Cellpose weights licence changes | Method cannot be used outside academic work | BSD-3-Clause tag as of 2026-12-21; record the weights file's checksum with results; micro-sam as fallback |

---

## 9. Open questions for the researcher

Only questions that affect soma and nucleus segmentation.

| # | Question | Why it matters | Related |
|---|---|---|---|
| Q1 | Is 40x C2 calbindin (or another PC marker), and does it fill the soma evenly or leave the nucleus dark? | Decides whether the soma mask includes the nucleus and how the Fiji threshold behaves | S3 |
| Q2 | What soma diameter do you expect in 3D? Your 2D areas give ~17 µm median; the spec assumed 25–35 µm | Sets diameters, rolling-ball radius, volume filters, and the overlap check | D9 |
| Q3 | What is the PC nucleus diameter, and how does it look in DAPI compared with granule-cell nuclei? | Sets the nucleus diameter (8–10 µm is a guess) and how to tell PC nuclei apart | — |
| Q4 | Are PC nuclei the only nuclei of interest? What is the nucleus measurement for? | Decides the nucleus ground truth and score. DAPI was so far used only to find focus, not to count nuclei | S2 |
| Q5 | Is 3D needed, given the stack (~12.5 µm) is thinner than a soma? How thick are the sections? | If 2D is enough, the pilot could be simpler and the lab's 2D annotations more useful | S7 |
| Q6 | Is the detector 12-bit or 16-bit, and were all slides imaged with the same settings? | Threshold calibration; whether one parameter set can serve all slides | S14 |
| Q7 | Where is `all_PCs.csv`, on which images were those PCs annotated, and do outlines exist? | Could give 2D ground truth or at least a size check | D8, D9 |
| Q8 | Who can annotate 3D crops, with which tool, and how many hours are available? Can a second person annotate one crop? | Annotation is the bottleneck of this pilot | E8, E9 |
| Q9 | Which mouse and genotype is each section G001–G004? Can a slide with known mutant and control tissue be copied to Midway3? | Without it the genotype-bias risk stays untested | S4, S11, D2 |
| Q10 | Does the PC marker get dimmer in mutant or old animals? | If yes, the Hard bucket should include such tissue before any decision is final | S11 |
| Q11 | Should a PC whose soma is cut by the section or by a tile edge be counted? Counted once per section? | Sets border and partial-soma rules for the later tile-level pipeline | S7 |
| Q12 | Will the results be used only for academic work? | Less pressing now: the weights repo is tagged BSD-3-Clause | — |
| Q13 | Is the copy on Midway3 scratch the only copy of this slide? | Scratch is purged; raw data should have a backup | D6 |
| Q14 | Should soma precision (or F1) on Hard be a gate in the decision rule, and should n be raised (e.g. 1024² test crops) before deciding? | JTPR ignores false positives, and ~20 pairs cannot resolve 5 points | Researcher |

---

## 9a. Project overview images (`Image_cache.zip`, read 2026-12-21)

The researcher's zip holds 66 max-projected, downsampled RGB PNGs (~600 px per section, 8-bit): 47 sections from 17 experiments at `40x_` and 19 sections from 10 experiments at `60x_1_3x_`. Files with the same prefix share stains and acquisition settings (researcher). What they show:

- **Placement verified.** `40x_2410_2414_5637_7474_A01_G003.png` matches our G003 mosaic built from grid indices (`scripts/preview_section.py`): same orientation, outline and missing tiles. The grid placement and axis signs, previously unverified, are right for this section.
- **One animal per section (inferred).** The number of IDs in a prefix matches the sections present (e.g. `40x_7072` → G001 only; `5008_5285` → G001–G002; four IDs → up to G004), so each G00k is probably a different mouse. Confirm with the researcher. If true, our G001/G002/G004 sections are other animals on the same slide, which allows held-out-by-animal training crops for any fine-tuning.
- **Large staining and quality variation between sections:** overall brightness and channel balance differ visibly (e.g. pale `7269…G004`, blue-washed `7102…G002`); tears, bubbles, folds, edge debris and skipped tiles (rectangular gaps, common at 60x). Parameters frozen on G003 may not transfer; external validity of a one-section pilot is weak (risk table), and a production run needs a tissue mask and empty-tile skip.
- **60x_1_3x is a different resolution** (~0.16 µm/px, inferred from 40x → 60x x 1.3 zoom). The pilot covers 40x only; any method would need re-validation at 60x.
- **Not usable for segmentation:** ~20x downsampled (a PC soma is ~3 px), 8-bit, max-projected, channel-to-colour mapping unknown. Useful as a free index of where the PC layer runs in every section, for placing crops in other experiments.

## 10. Setup and smoke-test status (2026-12-21)

All of the following ran on the allowed hardware only. **These are smoke tests: the masks come from default, untuned parameters, on a crop chosen without looking at the tissue. No number here is a benchmark result.** The smoke crop turned out to lie at the tissue edge, mostly off tissue or in the molecular layer, with no PC somata in view (QC figure from `scripts/viz_crop.py`), so these runs test plumbing only.

| Step | Job (node) | Result |
|---|---|---|
| Env + tools | login node | `.confocal` built; bftools 8.1.1; user Fiji with MorphoLibJ and the 3D Suite. Home quota freed first (old package caches deleted at the user's request) |
| 1 smoke, then full | 65653192, 65653449 (`amd`) | 98 G003 tiles, metadata only, 5 min 19 s. 1024 x 1024 x 28 x 4, uint16, dx 0.31074 µm, dz 0.45 µm, anisotropy 1.448, SignificantBits 16. X/Y stage positions absent (nominal grid used); Z from original metadata. Overlap: 31.8 µm nominal, 15–16 µm measured (section 4.1) |
| 2 smoke | 65653450 (`amd`) | `smoke_G003_0050` extracted, 28 x 4 x 512 x 512 uint16, voxel sizes kept, raw folder unchanged. **Intensities exceed 12 bits** (section 2) |
| 3a smoke | 65656980 (`amd`, 8 cores) | Fiji ran headless after three fixes (section 6.3). Writes all four contract files. Defaults kept 15 somata, 21 nuclei, 2 links; 24 s, 1.1 GB process-tree RSS (sacct MaxRSS 0.46 GB); 1.15 CPUs busy of 8 allocated |
| 3b check | 65653293 (`midway3-0282`) | Quadro RTX 6000, sm_75 supported, cpsam weights cached under `/project`, 3D eval with `use_bfloat16=False` ran |
| 3b smoke, `cpsam` | 65653453 (`midway3-0282`, 1 GPU) | Writes all four contract files. 45 soma objects (median ~30 µm³, i.e. fragments, not PCs), 64 nuclei, 17 links; 463 s, peak VRAM 3.1 GB (torch) / 5.7 GB (device). Masks later overwritten by the v2 run |
| 3b smoke, `cpsam_v2` | 65658589 (`midway3-0282`, 1 GPU) | 55 soma objects (median ~12 µm³), 43 nuclei (40 kept), 17 links; 452 s warm, so ~7.5 min per 512² crop is steady state at these settings, not a cold start. VRAM 3.1 / 5.7 GB |
| 3a/3b rerun after review fixes | 65659391 (`amd`), 65659494 (`midway3-0282`) | Fiji unchanged at 15 somata / 21 nuclei / 2 links (volume filter now in Python gives the same objects); 33 s, 1.135 CPUs busy. `cpsam_v2`: all 55 soma objects fall below the shared 300 µm³ floor, so 0 somata; 17 nuclei; 467 s including 5.5 s model load; `flow_threshold` no longer passed |
| Section preview | 65661195, 65661197 (`amd`) | Max projections of all 98 G003 tiles plus a grid mosaic (`scripts/preview_section.py`), 5.5 min. Grid placement lines up at the seams; the PC layer is clearly visible |
| Crops fixed | commit ae2c662; 65672740 (`amd`) | 7 pilot crops placed on the preview and committed before any segmentation of them: tuning `tune_std_G003_0020`, `tune_hard_G003_0012`; test 2 standard + 3 hard. All 8 crops extracted, raw folder unchanged. Test crops not segmented |
| Tuning crops, defaults | 65672838/40 (`amd`), 65672839/41 (`midway3-0282`) | Fiji: catches most PC somata at default settings (some merged, some dendrite pieces), 11–12 kept; 0 links, because PC nuclei are dim in DAPI and the Otsu nucleus threshold takes granule-cell clumps. `cpsam_v2` with [PC, DAPI]: segments ~1,100 granule cells per crop and no PCs; the shared volume filter leaves 9 and 0 objects. Nuclei: Cellpose separates granule nuclei individually; Fiji merges them. ~30 s vs ~450 s per crop |
| Zero-shot variant grid (pre-registered, commit 10822a5) | 65674607–24 (`midway3-0282`) | Tuning crops only. **PC marker alone fixes the soma run**: every PC-only variant outlines the PC somata cleanly (std crop 6–8, hard crop 14–15 kept, vs Fiji 11/12 with dendrite fragments on the std crop); PC + DAPI segments granule cells (39/23 objects, wrong). 3D vs 2D + stitch look alike, but 2D + stitch takes 45–60 s per crop vs 450–640 s (Fiji ~30 s). Diameter 53 px vs none: little difference. All PC-only variants link 0 nuclei: PC nuclei are not found by the global DAPI run, and in most PC somata the marker fills the nucleus (no dark hole at z 14), so the soma-gated nucleus step (docs/vfm_pc_research.md step 2) is next. Candidate to freeze: `pc2d_d53` (decision pending) |
| Fiji soma setting grid (pre-registered in `fiji.variants` before any run; 2 x 2 x 2) | 65683072–83, 65683131–34 (`midway3-0282`; `amd` queue was full) | Tuning crops only. Kept somata std/hard, then somata with a nucleus from the shared nucleus step: Otsu no opening dyn 2 (= defaults, reproduced exactly) 11/12, 5/2; Otsu dyn 4 3/11, 3/3; Otsu + 3 µm opening 2/3, 0/0 (both dyn); Li dyn 2 20/25, 1/5; Li dyn 4 6/9, 0/2; Li + opening dyn 2 10/9, 2/1; Li + opening dyn 4 10/8, 2/1. By eye: Otsu + opening erodes somata to small cores (the 3D ball is 7 planes deep on a 28-plane stack in which every soma is truncated in z); Li without opening floods dendrites and neuropil; dynamic 4 merges neighbours, which the 10,000 µm³ limit then deletes; Li + opening is Fiji's best (clean soma outlines, dendrites mostly gone) but misses several somata, merges some pairs and keeps small dendrite pieces, still short of Cellpose PC-only. Opening costs ~5.3 min per crop vs ~37 s without (on 0282, not comparable with `amd` timings). Not run: a per-plane (2D) opening, which would not erode in z |
| Soma-gated nucleus step (`05_soma_nuclei.py`, `pilotbench.nuclei`) | `srun` on `amd` | Measured first: where a plane cuts a PC nucleus it is a **dark hole in the PC marker and also dim in DAPI** (often one bright DAPI dot inside), so the survey's "per-soma DAPI-bright" recipe does not apply. Step: per-plane normalised PC marker inside each hole-filled, 1 µm-eroded soma; dark = < 0.6 x the plane's 75th percentile (Otsu split near the median; swept 0.4/0.5/0.6); enclosed (≤ 15 % on the in-plane rim); largest cross-section 5–14 µm; contrast ≤ 0.7. Nuclei found: std crop Fiji 5/11, Cellpose 2D 4/8; hard crop Fiji 2/12, Cellpose 2D 4/14; ~3 s per crop. Per-soma QC (`qc_soma_nuclei.py`): works when the nucleus shows as a hole (most std-crop somata); on the hard crop many somata show only a ~3 µm dark nucleolus-sized spot with a DAPI dot, i.e. the marker fills the nucleoplasm and the nucleus boundary is not visible; somata in the top planes show no nucleus (likely outside the stack). Open: what annotators will call the PC nucleus (Q1/Q3) |
| 4 smoke | 65653197 (`amd`); rerun after review fixes | 14 unit tests pass. The synthetic case gives the hand-computed values: soma F1 0.889, nucleus F1 1.0, JTPR 0.4 |

What the smoke runs already suggest, as things to check and not as results:

- Fiji's default nuclei threshold and Cellpose's soma run both find objects that are probably not PC somata or PC nuclei. That is expected before tuning, and is why nuclei are scored only inside ground-truth somata.
- The intensity range (PC marker up to 65,535) means any fixed threshold from the old 12-bit assumption would be wrong. The Fiji baseline uses automatic thresholds only.

After an independent code review the following were fixed: exact-fraction decision margin; projection by measured CPU use; shared volume filter for all methods; ground-truth preparation (`prepare_gt.py`); symmetric timing; `flow_threshold` no longer passed for 3D (Cellpose documents it as unused there); Fiji timeout kills the process group and keeps the log; stale outputs deleted before a run; results keyed by model; 2D + stitch fallback implemented (now a `cellpose.variants` entry); smoke manifests no longer overwrite the full one; bucket validation in step 4. Known and not fixed: the Borgefors distance transform in the Fiji watershed is isotropic in voxels; full-tile timing excludes `.oir` decoding (a production run would pay it).

Next steps. Engineer, not blocked: a per-tile preview of G003 (C2 and DAPI max projections) to place crops on the PC layer (needs approval to read pixels beyond the smoke crop); rerun the smoke on a crop that contains PCs and diagnose Cellpose's tiny objects (diameter on/off, 2D + stitch). Researcher: Q1, Q3, Q4, Q5, Q8, Q14. Then: fix crops, buckets and split in `pilot.yaml` before any mask is viewed; annotate; tune Fiji and fix Cellpose settings on tuning crops only, with both search spaces written down in advance; time one full tile per method.
