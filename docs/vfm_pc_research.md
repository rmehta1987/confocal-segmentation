# How VFMs find nuclei, and Purkinje-cell-specific options vs fine-tuning

Date: 2026-12-21. Synthesis of two literature/code reviews done for the pilot (docs/pilot_benchmark_plan.md), after zero-shot `cpsam_v2` found no PCs on the two tuning crops. Claims about the installed Cellpose 4.2.1.1 were checked against its source; web claims carry their source. **(inferred)** marks reasoning not yet tested on our data.

## Bottom line

1. **No reusable PC model exists.** No public weights or annotations for calbindin/Car8/PCP2 fluorescence soma segmentation were found (the one Hugging Face Cellpose-SAM PC model, `sebgoti/purkinje_cellposesam`, is trained on H&E). If zero-shot fails, the VFM is fine-tuned on our own annotations.
2. **Zero-shot is not ruled out yet.** The failure has two concrete causes in how it was called, both fixable without training:
   - DAPI was a second input channel, so ~1,100 crisp granule cells dominated ~10 PCs per crop (Cellpose segments "whatever image you give it", [issue #1407](https://github.com/MouseLand/cellpose/issues/1407)).
   - `do_3D` on a stack thinner than one soma: with diameter 53 px the volume is resized to `int(28 * 1.448 * 30/53)` = 22 px in z while a PC becomes ~30 px (`cellpose/models.py:268-269, 347`, verified). In the ZY/ZX views a PC has no top or bottom; granule cells do. Cellpose docs recommend `stitch_threshold` (2D per plane + stitching) when orthoviews are unsuitable ([do3d docs](https://cellpose.readthedocs.io/en/latest/do3d.html)).
3. **PC nuclei will not come from a global nucleus model.** Generalist nucleus models learn "nucleus = locally bright blob" (training sets are DSB2018/H&E-heavy) and Cellpose normalises with a global 1–99th percentile (`cellpose/models.py:35-45`), so bright granule nuclei set the range and dim PC nuclei fall below it. No benchmark stratified by nucleus brightness was found. Scale is not the issue (26–39 px is inside Cellpose-SAM's 7.5–120 px training range). Both methods should find the PC nucleus **inside each soma mask**.
4. **If fine-tuning is needed, it is small:** about 100–200 2D soma outlines (Cellpose 2.0: 100–200 ROIs human-in-the-loop, 500–1,000 offline, [Nat Methods 2022](https://www.nature.com/articles/s41592-022-01663-4); one Cellpose-SAM report: ~365 cells took F1 0.46 → 0.95, [CountAnywhere](https://pmc.ncbi.nlm.nih.gov/articles/PMC13733920)). A few person-hours in the Cellpose GUI, under 1 GPU-hour.

## Caveats found

- `min_train_masks=5` (`cellpose/train.py:264-270`, verified): training images with fewer than 5 masks are silently dropped. A z-plane with 3 PCs would vanish; set it to 1–2.
- `diameter` only rescales by 30/diameter (`cellpose/models.py:268-269`, verified); `channels` is ignored in Cellpose 4 (`models.py:224-225`); normalisation can be overridden with `lowhigh`, `percentile` or `tile_norm_blocksize` (`models.py:35-45`, verified).
- Calbindin-D28k is reported inside PC nuclei at intensity ≥ cytoplasm (Neuroscience 1997, DOI 10.1016/S0306-4522(97)00206-6, abstract only), so "nucleus = dark hole in the PC marker" may be faint; the DAPI-dim region inside the soma is the other cue. Try both.
- `cpsam_v2` outlines large dark-centred ring nuclei outside somata in the hard crop; probably not PC nuclei (inferred), so a soma gate is needed.
- micro-sam: docs say its models do not work well for fine filaments (dendrites); prompting with boxes from somata would work but is annotation-like, and if micro-sam were the VFM it could no longer be the neutral annotation tool (plan §7).

## Prior PC work (none reusable)

| Work | Method | Marker | Weights |
|---|---|---|---|
| Frasconi 2014 / Silvestri 2015 (bcfind) | NN + mean-shift, 3D centroids, F1 0.96 | L7-GFP light-sheet | Code only |
| miR-206 paper (PMC13345198) | "CellPose 2.0" on CALB1 | Calbindin IF | Not public |
| tanevskilab / `sebgoti/purkinje_cellposesam` | Cellpose-SAM fine-tune | H&E 20x | Public (MIT), wrong modality |
| QuPath / Aiforia studies | Counting | Calbindin / parvalbumin | No / proprietary |

## Benchmark-design consequences

- Report three arms: Fiji tuned, VFM zero-shot (best variant fixed on tuning crops), VFM fine-tuned (plan §4.3b already requires fine-tuning to be a separate method). Report annotation hours as a cost of the fine-tuned arm.
- Two tuning crops (~22 PCs) are thin for fine-tuning: add 3–4 training crops from tiles without test crops, ideally from other sections (G001/G002/G004, other animals) so test crops are held out by animal.
- Threshold + morphological opening + size filter is the standard classical soma-isolation recipe; no published PC-specific macro was found.

## Recommended order (effort inferred)

1. **Zero-shot variants on the tuning crops**, grid written down first (0.5 day, no annotation): PC marker only; `--mode 2d_stitch` (stitch 0.25) vs `do_3D`; diameter None vs 53 px.
2. **Soma-gated PC nucleus step for both methods** (0.5 day, no annotation): inside each slightly eroded soma, re-normalise DAPI to the soma's own percentiles, 3D smooth, take the largest compact component of plausible nuclear volume; try DAPI-high and PC-marker-low.
3. **Fiji search space**: add a ~3 µm opening before the watershed to cut dendrite trunks.
4. **Only if 1 fails**: fine-tune `cpsam_v2` in 2D on ~150–200 soma outlines from 3 planes of 5–6 training crops (Cellpose GUI, `min_train_masks` 1–2).
5. Annotate the 5 test crops in 3D from a neutral source in parallel, then freeze all arms and run the test crops once.
