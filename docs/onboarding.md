# Onboarding: cerebellum confocal segmentation project

Date: 2026-12-15. For RCC staff and lab members joining the project.

Statements are marked **Verified** (read from the files or code, or measured) or **(inferred)** (a guess that the researcher must confirm). Open questions and the plan are in [scoping.md](scoping.md).

---

## 1. The project in one paragraph

A biology lab images thin sections of mouse cerebellum on an Olympus FV5000 confocal microscope, with up to four fluorescent stains per section. They want to find cells automatically (segmentation), measure them, and compare the measurements across mouse genotypes and ages. There is about 80 TB of data. The researcher built a workflow from ImageJ/Fiji macros and Python scripts, written with an AI assistant, that runs one file at a time on a Windows desktop. Most recent effort went into stitching image tiles together cleanly; the measurement stage is unfinished. RCC is scoping how to improve the workflow, not just how to run it faster.

---

## 2. The biology, for non-biologists

### The tissue

The cerebellum is the part of the brain that coordinates movement. In a section it looks like a set of folded leaves (lobules). Each fold has the same layers, from outside to inside:

| Layer | What is in it | How it looks |
|---|---|---|
| Molecular layer (ML) | Purkinje-cell dendrites (branched input fibres), incoming nerve fibres, a few small cells | Few nuclei; fine texture |
| Purkinje-cell layer (PC band) | One row of Purkinje-cell bodies | A line of large round cells |
| Granular layer | Vast numbers of tiny granule cells | Dense with nuclei |
| White matter (WM) | Nerve fibres leaving and entering | Few nuclei; fibrous |

**Purkinje cells (PCs)** are large neurons. Each has a cell body (soma, about 20 µm across) in the PC band and a large, flat, tree-like set of dendrites reaching up through the molecular layer. PCs are the cells that degenerate in many inherited ataxias (movement disorders).

### The mice

| Statement | Status |
|---|---|
| Mice are called "BAC Q33", with groups written as strain x genotype (wild type, heterozygous, homozygous) | Verified in code comments |
| Older heterozygous mice were imaged at 15, 18, and 24 months | Verified in a script |
| The transgene carries a FLAG tag (a short label that antibodies can detect) | Verified in a script comment ("user note") |
| This is a polyglutamine-type disease model affecting Purkinje cells | (inferred); the disease is never named |
| Each number in a file name is one mouse, one per section | (inferred); four IDs match four sections on the sample slide |

### The stains

Fluorophores (verified from file metadata, 40x sample): channel 1 DAPI, channel 2 Alexa 488, channel 3 Alexa 555, channel 4 Alexa 647.

| Experiment | Channel | What it shows | Status |
|---|---|---|---|
| 40x | C1 | DAPI: all cell nuclei | Verified |
| 40x | C2 | Purkinje-cell marker, probably calbindin | Marker role verified in code; "calbindin" (inferred) |
| 40x | C3 | **Conflict.** One script labels it VGLUT1 (parallel-fibre synapses). The segmentation macro treats it as "aggregates" (protein clumps) | Unresolved; ask the researcher |
| 40x | C4 | VGLUT2 (climbing-fibre synapses onto PC dendrites) | Per one script label; (inferred) |
| 60x 1.3x | C1 | DAPI | Per script comment |
| 60x 1.3x | C2 | Alexa 488, probably calbindin | (inferred); script says "marker not stated in the sheet" |
| 60x 1.3x | C3 | Alexa 647 = FLAG (the transgene product) | Per script comment ("user note") |

The script that lists the 60x channels says the designations are "proposed, not approved".

### What the lab wants to measure

| Goal | Evidence |
|---|---|
| Purkinje-cell counts and sizes in the PC band | Macros exist |
| Aggregates inside Purkinje-cell bodies | Macro exists (threshold sweep only) |
| Layer outlines (molecular layer, white matter, PC band) | Review macros exist; purpose (inferred): layer area, thickness, or normalisation |
| Statistics by genotype and age | No code yet |
| "Tracking cells within the dendrites" | Reported second-hand. No code mentions dendrites. Meaning unknown; whether it is a goal should follow from scoping.md questions S1 and S2 |

DAPI is used only to find the focal depth, not to count nuclei.

---

## 3. Anatomy of the data

### Hierarchy

```
experiment prefix (40x_, 60x_, 60x_1_3x_)    same stains and microscope settings
  slide (a "Cycle" folder)                   one glass slide, several sections
    group G001..G00N                         one tissue section (inferred: one mouse)
      tile _0001.._NNNN                      one microscope field of view
        28 z-planes x 4 channels             a 3D stack per tile
```

### File naming

Example: `40x_2410_2414_5637_7474_A01_G003_0001.oir`

| Part | Meaning | Status |
|---|---|---|
| `40x_` | Experiment prefix: objective and stain set | Verified |
| `2410_2414_5637_7474` | Mouse IDs | (inferred) one per section |
| `A01` | Slide area | Verified |
| `G003` | Group = one tissue section | Verified |
| `0001` | Tile number within the section | Verified |

An "image key" in the code means everything up to the group, e.g. `40x_2410_2414_5637_7474_A01_G003`.

### One tile (verified with Bio-Formats in Fiji on Midway3)

| Property | Value |
|---|---|
| Size | 1024 x 1024 px, 28 z-planes, 4 channels, 16-bit |
| File size | ~255 MB |
| Pixel size | 0.3107 µm (field of view ~318 µm) |
| Z-step | 0.45 µm (stack depth ~12 µm) |
| Objective | 40x oil, zoom 1, pinhole 150 |

### Metadata and other files in a slide folder

| File | What it is |
|---|---|
| `matl.omp2info` | XML acquisition plan for the slide: sections, their polygon outlines, grid size, and each tile's grid position (xIndex, yIndex) |
| `matl_forVSIimages.omp2info` | Same content, but names `.vsi` files |
| `Map_A01.oir` | 2.8 MB low-resolution overview of the slide |
| `Stitch_A01_G00N.oir` | Stitched section made by the Olympus/cellSens software (32.7 GB for G003) |
| `*_C1_sum_pixels.csv` | Output of macro 1: DAPI signal per z-plane, one file per tile |

### What is on Midway3 now

| Location | Contents |
|---|---|
| `/scratch/midway3/<user>/40x_2410_2414_5637_7474/40x_2410_2414_5637_7474_Cycle/` | One slide, partial. The plan lists G001 77 tiles, G002 75, G003 98, G004 103. Present: G001 21 tiles (plus 20 CSVs), G003 all 98 tiles plus its stitched `.oir`. G002 and G004 absent |
| `/scratch/midway3/<user>/40x_2410_2414_5637_7474/confocal_stictching/` | The researcher's Python scripts (copy; read-only for us) |
| `/scratch/midway3/<user>/40x_2410_2414_5637_7474/confocal_stictching/macros/` | The researcher's ImageJ macros |
| `/project/rcc/<user>/Confocal/Image_cache.zip` | 66 small RGB previews (~460x600 px) for 27 slides (17 `40x_`, 10 `60x_1_3x_`). Fine for quality checks and layer outlines; far too small to see cells |
| `/project/rcc/<user>/Confocal/docs/` | These documents |

### Where things live on the researcher's Windows machine (from paths in the code)

| Path | Contents |
|---|---|
| `E:/.../FV5000` | Raw tiles, one "Cycle" folder per slide; `benchmarks/getzsumresults.csv` |
| `E:/.../cellSens Desktop/Stitched/` | Vendor-stitched images (`OIR files`, `16 bit files`) |
| `E:/.../cellSens Desktop/Analysis folders/<key>_ANALYSIS/` | Per-section working folder: `maxproj/`, `maxproj_shading_basic[_v2]/`, `stitched_imagej/`, `cellsens_reference/` |
| `E:/.../scripts/` and `scripts/analysis_out/` | The code and its outputs |
| `C:/Users/.../Confocal supplements/` | Test sets, blind-rating sets, example figures |

### Scale

About 255 MB per tile and about 90 tiles per section. If all 80 TB is raw tiles, that is roughly 300,000 tiles and 3,500 sections. This is unconfirmed: the total may include stitched files and exports. Projected tiles are ~8 MB each, so about 2.5 TB in total under the same assumption.

---

## 4. The current pipeline, step by step

| Step | What it does | Macro or script | Output |
|---|---|---|---|
| 1. Find focus | Per tile, sums the DAPI signal on each z-plane. Per section, adds the tile profiles, finds the peak, and sets a window of peak ±5 planes (11 planes, ~5 µm) | `1_Macro_find_z_sums.ijm`, `1_Macro_find_z_sums_unattended.ijm` | `getzsumresults.csv`; per-tile CSVs written into the raw-data folders |
| 2. Project | Collapses each tile to 2D by taking the brightest value over the window (maximum projection). If the window does not fit in the stack, the section is listed as "needs retake" (the window is not shifted to fit) | `2_Macro_maxproject_tiles.ijm`; job-list variants `maxproject_from_joblist.ijm`, `2b_Macro_maxproject_pertile_window_TEST.ijm` | `<key>_ANALYSIS/maxproj/*_MAX.tif` |
| 3. Stitch | Corrects uneven illumination per channel (BaSiC, from up to 80 tiles); places tiles on a measured grid (40x: ImageJ registration plus a robust grid fit; 60x: geometry only, because registration fails there); evens out a per-channel brightness tilt using tile overlaps; blends tiles | `3_Macro_stitch_all_images_v2_plane.ijm` (latest; its header calls it a test version) | `<key>_imagej_stitched_basic_v2.tif` |
| 4. Check stitches | Measures brightness steps at seams, tile placement errors, and shading; compares with vendor stitches; blind rating by eye; decides whether a section needs per-tile focus windows | Python scripts (section 5) | CSVs, maps, rating sets |
| 5. Region outlines | Opens auto-proposed outlines (outer and inner molecular-layer edge, white matter, PC band) for manual keep/edit/reject | `open_auto_rois_in_fiji.ijm`, `verify_auto_rois.ijm` | Verified `.roi` files |
| 6. Segment | PC marker channel: clear everything outside the PC band outline, threshold, keep particles of 1000 px or more. Then channel 3: clear outside the PC mask and sweep thresholds from 3000 upward in steps of 500, recording count and size at each | `Macro.ijm.ijm.ijm`, `later_5_threshold_sweep.ijm`, `pc_threshold_picker.ijm`, `pc_size_sweep.ijm`, `pc_watershed_test.ijm` | PC ROIs; summary CSVs and plots |
| 7. Statistics | Not started | None | None |

Notes:

- Steps 1 and 2 each read all the raw data. Macro 2 assumes 13 MB/s, which is about 70 days for 80 TB on one desktop.
- Step 6 was developed on vendor-stitched (cellSens) 16-bit exports, before step 3 existed. It has not been re-run on the new stitches.
- Step 6 is interactive. Thresholds are chosen by eye on representative images, one per strain x genotype group.
- Nothing measures anything from the molecular-layer or white-matter outlines yet.

---

## 5. Code map

All code is in `/scratch/midway3/<user>/40x_2410_2414_5637_7474/confocal_stictching/`. It holds 42 Python scripts, 1 PowerShell script, 2 logs, and a `macros/` folder with 25 files.

### ImageJ macros (`macros/`)

**Focus and projection**

| File | Purpose |
|---|---|
| `1_Macro_find_z_sums.ijm` | DAPI z-profile per tile and focus window per section |
| `1_Macro_find_z_sums_unattended.ijm` | Same, without dialogs |
| `2_Macro_maxproject_tiles.ijm` | Maximum projection of every tile over the section window |
| `2b_Macro_maxproject_pertile_window_TEST.ijm` | Test: projection with a separate window per tile, from a job file |
| `maxproject_from_joblist.ijm` | Projection from a job file (`src|dst|z_start|z_end`); resumable |
| `later_6_Macro_maxproject_and_stitch_group.ijm` | Early one-section project-and-stitch |

**Stitching**

| File | Purpose |
|---|---|
| `3_Macro_stitch_all_images_v2_plane.ijm` | Latest stitcher: BaSiC shading, grid fit, per-channel tilt correction (2026-12-01) |
| `3_Macro_stitch_all_images.ijm` | Previous stitcher, kept unchanged |
| `3_Macro_stitch_all_images_before_eta.ijm.bak`, `3_Macro_stitch_all_images_before_robustfit.ijm.bak` | Backups of earlier versions |
| `later_3_Macro_stitch_with_python_seam_fit.ijm` | Variant using the Python seam-based shading fit |
| `later_7_Macro_stitch_with_imagej.ijm` | First ImageJ replacement for the vendor stitch, one section at a time |
| `basic_estimate.ijm` | Estimates a flat field for one section and channel with the BaSiC plugin |
| `reg_variants.ijm` | Tests ImageJ tile registration with different settings |
| `export_oir.ijm` | Exports the channels of a vendor-stitched `.oir` to TIFF |
| `LSM900_5x_batch_pairwise_stitch.ijm` | Unrelated: pairwise stitching for a different microscope (July) |

**Region outlines**

| File | Purpose |
|---|---|
| `open_auto_rois_in_fiji.ijm` | Shows the four auto-proposed outlines as an overlay |
| `verify_auto_rois.ijm` | Review tool: edit, keep, or reject each outline; saves verified ROIs |

**Segmentation and thresholds**

| File | Purpose |
|---|---|
| `Macro.ijm.ijm.ijm` | PC soma detection, combined PC mask, channel 3 aggregate threshold sweep |
| `later_5_threshold_sweep.ijm` | Threshold x circularity sweep with particle analysis |
| `pc_threshold_picker.ijm` | Pick the PC threshold by eye on representative images, with size checks |
| `pc_size_sweep.ijm` | Sweep the threshold; count PCs of plausible size (110–459 µm²) |
| `pc_watershed_test.ijm` | PC counts with and without splitting touching cells, at thresholds 16000, 20000, 24000 |
| `later_3_Macro_find_thresholds.ijm` | Finds display ranges for 16-bit images (for figures) |
| `later_4_Macro_set_thresholds.ijm` | Applies display ranges and merges channels (for figures) |

### Python scripts

**Inventory, export, and batch drivers**

| File | Purpose |
|---|---|
| `confocal_counts_window.py` | Counts raw tiles, zero-byte tiles, and stitched files by magnification and month |
| `extract_tile_grid.py` | Extracts each tile's grid position from `matl.omp2info` to CSV |
| `export_all_oir_channels.py` | Exports channels of every vendor-stitched 40x `.oir`, one Fiji at a time |
| `export_60x_oirs.py` | Same for three 60x sections |
| `stitch_projected_unstitched.py` | Runs the stitcher on sections that are projected but not stitched |
| `stitch_remaining4.py` | Same for four leftover sections |
| `classify_imagej_stitches.py` | Lists ImageJ stitch files to keep or delete |

**Tile placement (registration)**

| File | Purpose |
|---|---|
| `cs_register_tiles.py` | Locates each tile inside the vendor stitch to learn where the vendor software placed it. Several other scripts load functions from it |
| `register_tiles.py` | Constrained tile registration for 60x, where ImageJ registration fails |
| `diagnose_registration.py` | How far final tile positions are from the nominal grid; counts gaps between tiles |
| `diagnose_affine.py` | Fits a linear grid model to registered positions |
| `diagnose_grid_features.py` | Relates grid problems to focus-window features |
| `diagnose_bands_grid.py` | Focus window versus stack edges for sections with black bands or grid lines |
| `diagnose_bands_tiles.py` | Per-tile content and layout for black-band sections |
| `diagnose_zero_rows.py` | Finds all-zero rows and columns in projected tiles |

**Shading (flat field) from seams**

| File | Purpose |
|---|---|
| `seam_gain.py` | Estimates the illumination profile from tile overlaps alone |
| `seam_eval.py` | Compares candidate flat fields on one 60x section |
| `seam_scan.py`, `seam_scan60.py` | Parameter scans for `seam_gain.py` (40x and 60x) |
| `tile_field_test.py`, `tile_scalar_test.py` | Tests of per-tile brightness corrections |

**Seam and grid quality metrics**

| File | Purpose |
|---|---|
| `seam_map.py` | Brightness step at every tile-pair overlap (library used by others) |
| `seam_maps_new.py` | Seam maps for chosen sections and output folders |
| `seam_stats_v2_all.py` (+ `.log`) | Seam statistics for all v2 stitches |
| `tilemap_v2.py` (+ `.log`) | Per-tile seam scores joined to z-profile features, 84 sections |
| `seam_step_metric.py`, `seam_rows.py`, `grid_metric.py` | Single-section seam and periodic-grid measures |
| `seam_crop.py`, `make_seam_crops.py` | Side-by-side crops of ImageJ versus vendor stitches |
| `stitch_preview.py` | Side-by-side previews, vendor versus ImageJ stitch; contains the 40x channel labels |

**Human rating**

| File | Purpose |
|---|---|
| `pick_gridline_images.py` | Pop-up tool to tick sections that show black bands or other problems |
| `build_blind_pertile.py` | Builds a shuffled blind set: section-window versus per-tile-window stitches |

**Per-tile focus window**

| File | Purpose |
|---|---|
| `make_pertile_jobs.py` | Builds the job file for the per-tile window test |
| `run_pertile_test.ps1` | Runs that test: 563 tiles, 6 sections, then the v2 stitch |
| `pertile_compare.py` | Compares seam scores, section window versus per-tile window |
| `pertile_decision.py` | Rule: use per-tile windows if at least 50% of tiles peak outside the section window; 40–50% means review by eye |
| `pertile_transfer_manifest.py` | Lists raw tiles needed to extend the test to all eligible sections |

**Acquisition-settings audit**

| File | Purpose |
|---|---|
| `oir_settings_audit.py` | Parses acquisition settings from `.oir` headers and reports differences |
| `oir_settings_audit_fv.py` | Same, reading one raw tile per section, with a resumable cache |
| `oir_settings_compare_all.py` | Compares settings across all 40x and 60x sections |
| `oir_settings_variants.py` | Groups sections by distinct settings |

**Figures**

| File | Purpose |
|---|---|
| `older_q33het_stitch_examples.py` | Overview figure of 60x 1.3x stitches from older heterozygous mice (15, 18, 24 months) |

---

## 6. Timeline and current status

Dates are file modification times.

| When (2026) | Activity |
|---|---|
| July 24 | Unrelated stitching macro for another microscope |
| Oct 27 – early Nov | PC and aggregate segmentation macros, on vendor-stitched images |
| Nov 18 – 25 | Focus-window and projection macros; first ImageJ stitching; outline review and PC threshold tools (Nov 25) |
| Nov 29 – Dec 7 | Almost entirely stitch quality: seams, black bands, registration, shading, per-tile focus windows |
| Dec 14 | One slide and the code copied to Midway3 |

**Status.** Projection and stitching work on the desktop for at least 84 sections. Segmentation has not moved since late November and has no final method. No dendrite, layer, or statistics code exists. The scientific goal needs confirming with the researcher.

---

## 7. Known issues and gotchas

| Issue | Detail | What to do |
|---|---|---|
| Vendor stitch is probably misread | Bio-Formats reports `Stitch_A01_G003.oir` as 11154x3550 px. Its 32.7 GB size and 13-row grid imply ~13,000 rows | Do not rely on `Stitch_*.oir`. Use tiles plus the grid |
| `num_pixels` column is mislabeled | In `*_C1_sum_pixels.csv` it holds the area in µm² (101,250 = 1024² x 0.3107²), not a pixel count | Harmless (proportional), but do not treat it as pixels |
| Macro 1 writes into raw-data folders | The per-tile CSVs sit beside the `.oir` files | Keep raw data read-only in any new pipeline |
| Windows-only paths | Hard-coded `E:/` and `C:/Users/` paths and `ImageJ-win64.exe -batch` throughout | Nothing runs on Midway3 without changes |
| Scripts run each other's source | Several scripts load functions with `exec(open(...).read().split(...))` | Running order and working directory matter; fragile |
| Missing files | `proto.py` and `eval3_lib.py` (imported); the generator of the `_AUTO` outlines; `getzsumresults.csv`; `representative_images.csv`; `all_PCs.csv` | Ask the researcher |
| Thresholds tuned on vendor images | Absolute 16-bit values (2000; 3000 and up; 16000–24000) chosen on cellSens exports | Expect to recalibrate on new stitches, or replace thresholds |
| BaSiC not on Midway3 | The Fiji module lacks the BaSiC plugin that macro 3 needs | Install into a user copy of Fiji, or use a Python equivalent |
| Overlap is ~5%, not 10% | Metadata says 10%. The measured tile step is 972.6 / 975.5 px on 1024 px tiles, with a small skew | Use the measured step for tile positions |
| 60x registration fails in ImageJ | Positions "collapse"; the pipeline uses geometry only at 60x | Keep in mind if stitching 60x |
| No clamping of the focus window | If peak ±5 leaves the stack, the section is marked "needs retake" and skipped | Decide whether to shift the window instead |
| Focus is chosen from DAPI only | The sharpest depth for nuclei may not suit dendrites or puncta | See scoping.md decision K2 |
| The 40x channel 3 identity conflicts | VGLUT1 in one script, aggregates in the main macro | Ask the researcher |
| Latest stitch macro is labeled a test | Its header says "TEST VERSION"; the earlier macro is kept beside it | Confirm which one the researcher treats as current |
| Extra file types in the raw tree | A script treats `<key>_NNNN_0001.oir` as "pre-projected", and slides can have `_Cycle_01`, `_Cycle_02` | Confirm which files are authoritative |
| Zero-byte files | Scripts check for zero-byte tiles and stitched files, so they occur | Inventory before processing |
| Midway3 environment | No `xvfb-run` and no GPU on the login node; system Python is 3.8 | Use compute nodes, GPU partitions, and a project mamba environment from `python/miniforge-25.3.0` (see scoping.md section 5.1) |
| Sample data is incomplete | G001 has 21 of 77 tiles; G002 and G004 are absent | Use G003 for tests |

---

## 8. Glossary

| Term | Meaning |
|---|---|
| Aggregate | A clump of misfolded protein inside a cell; a hallmark of polyglutamine diseases |
| BAC transgenic | A mouse carrying an extra piece of DNA (a bacterial artificial chromosome) with a gene of interest |
| BaSiC | A method and Fiji plugin that estimates uneven illumination from many tiles and corrects it |
| Bio-Formats | The library ImageJ uses to read microscope file formats, including `.oir` |
| Calbindin | A protein abundant in Purkinje cells; a common stain to make them visible |
| cellSens | Olympus software that controls the microscope and makes the vendor stitch |
| Channel | One stain's image; this data has up to four per tile |
| Confocal | A microscope that images one thin focal plane at a time |
| DAPI | A stain for DNA; shows every cell nucleus |
| Dendrite | A branched extension of a neuron that receives inputs |
| Fiji / ImageJ | Free image-analysis program; Fiji is ImageJ bundled with plugins |
| FLAG | A short tag added to a protein so antibodies can detect it |
| Flat field / shading | Uneven brightness across a field of view, usually dimmer at the edges |
| Genotype | Which gene variants an animal carries: wild type (WT), heterozygous (Het, one copy), homozygous (Homo, two copies) |
| Ground truth | Human-checked answers used to score a method |
| Headless | Running a program with no graphical window, as on a cluster |
| Instance segmentation | Outlining each object separately, as opposed to marking all "cell" pixels as one class |
| Macro (`.ijm`) | A script in ImageJ's own language |
| Maximum projection | Collapsing a 3D stack to 2D by keeping the brightest value at each position |
| Molecular layer (ML) | Outer cerebellar layer containing the Purkinje-cell dendrites |
| `.oir` | Olympus image file format |
| Pixel classifier | A tool trained from a few painted examples to label each pixel (e.g. layer A or B) |
| Polyglutamine (polyQ) | A stretch of repeated glutamine in a protein; expanded repeats cause several ataxias. "Q33" (inferred) refers to a repeat length |
| Precision / recall | Of the objects found, the share that are real / of the real objects, the share that were found |
| Purkinje cell (PC) | Large output neuron of the cerebellar cortex |
| ROI | Region of interest: a saved outline |
| Section / group | One slice of tissue on a slide; "group" (G001…) in file names |
| Slurm array | A way to submit many similar jobs to the cluster at once |
| Soma | The cell body |
| Stitching | Assembling overlapping tiles into one large image |
| Tile | One field of view of the microscope |
| VGLUT1 / VGLUT2 | Proteins marking two kinds of excitatory synapse: parallel-fibre (VGLUT1) and climbing-fibre (VGLUT2) |
| Watershed | An image operation that splits touching objects |
| White matter (WM) | Tissue made of nerve fibres |
| Z-plane / z-stack | One focal depth / the set of depths imaged for a tile |

---

## 9. Where next

Open questions, key decisions, the validation plan, and proposed phases are in [scoping.md](scoping.md).
