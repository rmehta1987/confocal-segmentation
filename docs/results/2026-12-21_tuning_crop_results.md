# Outlining Purkinje-cell bodies and their nuclei in confocal stacks: Fiji versus the foundation model Cellpose-SAM on two tuning crops

*Interim report, 21 December 2026. No cells have yet been outlined by hand, so there is no reference to score against: every count below is the number of objects a method returned, not a measure of accuracy. The results come from the two tuning crops only; the five test crops have been cut out but deliberately not analysed.*

## Summary

We compared two ways of automatically outlining Purkinje-cell (PC) bodies (somata) and their nuclei in 3D confocal stacks of mouse cerebellum. One is a conventional image-processing pipeline in Fiji. The other is Cellpose-SAM, a microscopy foundation model: a general-purpose model for outlining cells in microscopy images, which we used as supplied, without training it on our images (zero-shot). Both were run on two small regions (crops) of the PC layer: a standard crop with well-separated somata and a hard crop with touching somata.

With default settings, Fiji outlined most PC somata but also returned fragments of the PC dendritic arbor. Cellpose-SAM, given both the PC-marker and DAPI channels, outlined mostly granule cells.

Cellpose can treat a stack as one 3D volume, or outline each optical section in 2D and then join the outlines across sections. The two gave outlines indistinguishable by eye, but the 2D route took one-tenth of the time: about 50 s per crop on one graphics processor (GPU), against about 30 s for Fiji on an ordinary processor (CPU).

Neither method found PC nuclei when it searched the whole crop for nuclei. In these stacks a PC nucleus is not a bright DAPI object: where an optical section cuts through it, it appears as a dark hole in the PC marker and is dim in DAPI. A nucleus step shared by both methods therefore looks for such an enclosed dark region inside each soma. On the standard crop it found a nucleus in about half or more of the PC somata (5 of 11 for Fiji; 4–5 of 6–8 for Cellpose given the PC marker alone). On the hard crop it found one in only 2 of 12 somata for Fiji and 3–5 of 14–15 for Cellpose given the PC marker alone. There the PC marker often fills the interior of the nucleus, and only a dark spot the size of a nucleolus is visible.

## Data and crops

The data are one sagittal section of mouse cerebellum (section G003), imaged on a confocal microscope with a 40x objective as 98 adjacent tiles, each a stack of 28 optical sections in four channels. Two channels are used here: DAPI, and the PC marker (calbindin, inferred). The original 16-bit intensities were used throughout.

We cut seven crops from this section, each 159 x 159 µm and the full 12.6 µm depth of the stack, and placed them on the PC layer using an overview image of the whole section (Figure 1). Each crop carries two labels, recorded before any crop was analysed. Its difficulty is **standard** if the PC somata are bright and well separated, and **hard** if they touch, are dim, or are crowded by dendrites. Its purpose is **tuning** (two crops, on which the methods' settings may be adjusted) or **test** (five crops, reserved for the final comparison). Tuning and test crops come from different tiles.

| Crop | Tile | Purpose | Difficulty | Why it was chosen |
|---|---|---|---|---|
| `tune_std_G003_0020` | 0020 | Tuning | Standard | A row of bright, separated somata at the edge of the granule layer |
| `tune_hard_G003_0012` | 0012 | Tuning | Hard | A dense diagonal row of touching somata |
| `test_std_G003_0074` | 0074 | Test | Standard | Separated somata along a curved PC layer, with thick dendrite trunks |
| `test_std_G003_0083` | 0083 | Test | Standard | A short row of separated somata below the granule layer |
| `test_hard_G003_0033` | 0033 | Test | Hard | Dim somata among thick dendrites |
| `test_hard_G003_0048` | 0048 | Test | Hard | A touching pair and dim somata at the granule-layer boundary |
| `test_hard_G003_0086` | 0086 | Test | Hard | Dim somata along the granule-layer edge |

![Figure 1](figures/fig1_section_overview_crops.png)

**Figure 1. Section G003 and the positions of the seven crops.** A maximum-intensity projection of the whole section (98 tiles): each pixel shows the brightest value through the 28 optical sections. Green, PC marker; magenta, DAPI; brightness is adjusted for display. Small yellow numbers mark the top-left corner of each tile and give its number. Boxes mark the crops: yellow, tuning; cyan, test. Each box label gives the purpose (T, tuning; E, test, for "evaluation"), the difficulty (s, standard; h, hard) and the tile number, so "T s 0020" is the standard tuning crop in tile 0020. The PC layer is the single row of bright green somata between the magenta granule layer and the outer molecular layer.

## Results

Table 1 gives the counts for each method. Figures 2 and 3 show one optical section of each crop, and Figure 4 shows every soma from one Cellpose setting with its nucleus candidate.

**Table 1. Somata kept and PC nuclei found on the two tuning crops.** Counts cover the whole 3D crop after the shared clean-up. With no hand-drawn reference, these are object counts, not correct detections; the right-hand column records what the outlines in Figures 2 and 3 show. Run time is the total elapsed time for one crop, including starting the software and reading and writing files, plus about 3 s for the nucleus step. Fiji ran on CPU and Cellpose on one GPU.

| Method and setting (short name) | Somata kept, standard / hard crop | Somata with a nucleus found, standard / hard crop | Run time per crop | What the outlines show |
|---|---|---|---|---|
| Fiji, defaults | 11 / 12 | 5 / 2 | 30–34 s | Most PC somata, a few merged pairs, and fragments of the dendritic arbor on the standard crop |
| Cellpose, PC + DAPI, 3D, diameter 53 (`base`) | 9 / 0 | 0 / 0 | 451–456 s | Granule cells; no PC somata |
| Cellpose, PC + DAPI, 2D + stitching, diameter 53 (`both2d_d53`) | 39 / 23 | 5 / 3 | 48–49 s | Mostly granule cells, with some PC somata in the lower optical sections; some "nuclei" are found inside granule-cell objects and are false |
| Cellpose, PC only, 3D, diameter 53 (`pc3d_d53`) | 6 / 15 | 4 / 3 | 451–455 s | PC somata, cleanly outlined; touching cells separated |
| Cellpose, PC only, 3D, no diameter (`pc3d_dnone`) | 6 / 15 | 4 / 3 | 639–645 s | As above |
| **Cellpose, PC only, 2D + stitching, diameter 53 (`pc2d_d53`)** | **8 / 14** | **4 / 4** | **48–50 s** | **As above, at one-tenth of the 3D run time** |
| Cellpose, PC only, 2D + stitching, no diameter (`pc2d_dnone`) | 8 / 15 | 5 / 5 | 60–61 s | As above |

**Somata.** The two-channel input was the main cause of Cellpose's initial failure. The model is trained to ignore channel order and cannot be told which channel shows nuclei, so adding DAPI presented about a thousand bright granule cells per crop alongside about ten PCs, and the model outlined mostly the granule cells.

With the PC marker alone, every setting outlined the PC somata and, on the hard crop, separated the touching somata at least as well as Fiji's watershed (Figure 2). On the standard crop the Cellpose outlines also excluded the dendritic arbor that Fiji's Otsu threshold captured (Figure 3).

The choice between 3D and 2D + stitching made no visible difference to the outlines but a large difference to cost: about 50–60 s per crop for 2D + stitching against 450–640 s for 3D. A likely explanation is that, with the 53-pixel diameter given, Cellpose rescales the 28-section stack to only 22 pixels deep while a rescaled PC soma is about 30 pixels across, so in the side views used by 3D processing a PC has no top or bottom. Giving the expected diameter, or omitting it, changed little.

**Nuclei.** On the standard crop, the nucleus step found a nucleus in about half or more of the PC somata of every method (Fiji 5 of 11, Cellpose 4–5 of 6–8). These nuclei appear as large dark regions of 7–12 µm in the lower optical sections, dim in DAPI and often containing a single bright DAPI dot (Figure 3, Figure 4a). Somata whose bodies lie in the upper optical sections showed no nucleus, plausibly because the nucleus lies above the imaged depth.

On the hard crop, nuclei were found in only 2 of 12 Fiji somata and 3–5 of 14–15 Cellpose somata. Here many somata showed only a dark spot about 3 µm across around a bright DAPI dot, consistent with a nucleolus. The PC marker filled the rest of the nucleus, so its boundary was not visible (Figure 4b), and the nucleus outlines accepted in Figure 2 are correspondingly small. This pattern would arise if the PC marker enters the nucleus in these cells; we have not verified this against the staining protocol. Whether such cells should count as having a detectable nucleus is a question of definition for the hand annotation, not of method tuning.

The nucleus step can only be as good as the somata it is given. Inside the granule-cell objects of the two-channel setting it also accepted a few dark regions as "nuclei", which are false.

![Figure 2](figures/tune_hard_G003_0012_z9_variants_nuclei.png)

**Figure 2. Somata and nuclei found by each method in a difficult region of the Purkinje-cell layer (crop `tune_hard_G003_0012`).** The hard tuning crop, 159 x 159 µm, from tile 12 of the section in Figure 1. Its PC somata are densely packed and many touch. One of its 28 optical sections is shown: section 9 ("z-plane 9 of 28"), the one that cuts through the most nuclei. The first column ("raw") is the image before outlining. The other five show Fiji with default settings and four Cellpose settings, titled by input ("PC only" or "PC+DAPI"), handling of the stack ("3D" or "2D+stitch") and diameter given ("d=53", in pixels, or "no d"). Each title then gives three counts for the whole 3D crop, including objects outside this section: somata kept, nuclei found, and nuclei linked to a soma. The last two are equal by construction, because a nucleus is only searched for inside a soma. Top row: PC marker (green, "ch 1") overlaid on DAPI (magenta, "ch 0"), with somata outlined in yellow and the nucleus found inside each soma in cyan. Bottom row: the same nucleus outlines on DAPI alone (grey). Brightness is adjusted separately for each channel, for display only. Scale bar, 20 µm.

![Figure 3](figures/tune_std_G003_0020_z6_variants_nuclei.png)

**Figure 3. Somata and nuclei found by each method in a typical region of the Purkinje-cell layer (crop `tune_std_G003_0020`).** The standard tuning crop, 159 x 159 µm, from tile 20 of the section in Figure 1. Its PC somata are bright and well separated, lying in a row along the edge of the densely packed granule-cell layer (magenta). Layout, titles and colours are as in Figure 2. Optical section 6 is shown, the one that cuts through the most nuclei in this crop.

![Figure 4a](figures/fig4a_soma_nuclei_qc_std.png)

![Figure 4b](figures/fig4b_soma_nuclei_qc_hard.png)

**Figure 4. Nucleus candidates in every Cellpose soma (PC only, 2D + stitching, diameter 53; `pc2d_d53`).** (a) The standard tuning crop of Figure 3; (b) the hard tuning crop of Figure 2. Each soma is shown as a pair of images, PC marker on the left and DAPI on the right, in the optical section where its nucleus candidate is largest (or, if there is none, where the soma is largest). Yellow, soma outline; cyan, accepted nucleus; red, rejected candidate. Above each pair, the first line gives the soma number, the optical section and the outcome of the nucleus step, and the second gives three measurements of the candidate. "d" is the diameter of its largest cross-section. "contrast" is the brightness of the PC marker inside the candidate divided by that in the rest of the soma, so lower means darker. "rim" is the fraction of the candidate on the rim of the area searched, so 0.00 means fully enclosed. For example, "soma 3 z5: ok" over "d 6.6 um, contrast 0.54, rim 0.00" in (b) is soma 3 in optical section 5, with an accepted nucleus 6.6 µm across, 0.54 times as bright as the rest of its soma and fully enclosed. Outcomes: *ok*, accepted; *size_out_of_range*, largest cross-section outside 5–14 µm; *only_rim_regions*, every dark region touches the soma edge. In the last case there is no candidate to measure, and the measurements read "nan" (not a number). The top line of each part names the Cellpose setting, the crop and the dark cut-off ("hole_frac=0.6"). Brightness is adjusted separately in each image; images are enlarged and not to a common scale.

## Limitations

These results are preliminary, and five limitations apply.

*No hand-drawn reference.* No cells have been outlined by hand yet, so the counts in Table 1 give the number of objects each method returned, not the number it got right, and every judgement of quality comes from inspecting the figures.

*Little data.* Only two crops were analysed, both from one section of one animal. The researcher's overview images show large differences in staining between sections, so settings that work here may not work elsewhere.

*Settings chosen on the same crops.* The cut-offs of the nucleus step were chosen on these two crops, so its results here are likely to be optimistic. Fiji and Cellpose, by contrast, ran with default or near-default settings and may improve with tuning.

*Shallow stacks.* Each stack is 12.6 µm deep, less than the diameter of a PC soma (about 17 µm). Every soma is therefore cut off at the top or bottom of the stack, and many nuclei lie partly or entirely outside it.

*Nuclei that cannot be seen.* In many cells of the hard crop, the PC marker is as bright inside the nucleus as in the surrounding cytoplasm. The edge of the nucleus is then invisible in both channels, and neither a method nor a person can outline it.

## Next steps

1. Decide what counts as a PC nucleus for scoring: an outline only where the nuclear boundary is visible, or a position (for example the DAPI dot associated with the nucleolus) that links a soma to its nucleus without an outline.
2. Fix one Cellpose setting for the test crops; `pc2d_d53` (PC marker only, 2D + stitching, diameter 53) is the leading candidate on speed.
3. Tune the Fiji pipeline on the tuning crops, for example with a morphological opening to remove dendrite fragments, then fix it and the nucleus step.
4. Have the five test crops outlined by hand in 3D, by someone who has not seen any method's output, and score all the fixed methods on them once.

## Technical details

This section records the exact settings needed to reproduce the results. It is not needed to follow the report.

**Images.** Section G003 of dataset `40x_2410_2414_5637_7474`; Olympus FV5000 confocal, 40x objective. 98 tiles of 1024 x 1024 pixels x 28 optical sections x 4 channels, 16-bit. Voxel size (the size of one 3D pixel) 0.311 x 0.311 x 0.45 µm. Channel 0 is DAPI; channel 1 is the PC marker (Alexa Fluor 488; calbindin, inferred). Raw `.oir` tiles were read with Bio-Formats 8.1.1 and never rescaled to 8 bits.

**Crops.** 512 x 512 pixels x 28 sections (159 x 159 x 12.6 µm). The difficulty label (called `bucket` in the configuration) and the purpose label (called `split`) of each crop were committed to the configuration before any crop was segmented.

**Figure 1.** Maximum-intensity projection over all 28 optical sections, downsampled four-fold and placed on the acquisition grid at the measured tile step (972.6 x 975.5 pixels). Both channels are linearly stretched between the 1st and 99.7th percentiles of the whole section.

**Figure 4.** Each small image is stretched between its own 1st and 99.5th percentiles and enlarged two-fold. "d" is the largest in-plane equivalent diameter (the diameter of a circle of the same area). "contrast" is the median normalised PC marker inside the candidate divided by that in the rest of the soma. "rim" is the fraction of the candidate's voxels on the rim of the search region.

**Fiji.** Each channel was passed to headless Fiji 2.16.0/1.54p as a calibrated 16-bit stack and processed with a macro: rolling-ball background subtraction (radius 78 pixels for somata, 40 for nuclei), 3D Gaussian smoothing (sigma 2.0 pixels in x and y for somata, 1.0 for nuclei, with the z sigma divided by the voxel anisotropy of 1.45), a whole-stack Otsu threshold, and a MorphoLibJ 1.6.5 distance-transform watershed in 3D (Borgefors distance; dynamic 2.0 for somata, 1.5 for nuclei). These are untuned defaults.

**Cellpose-SAM.** Cellpose 4.2.1.1 with the default `cpsam_v2` weights, run zero-shot (no training on our images) on one Quadro RTX 6000 (24 GB; bfloat16 disabled because the Turing architecture lacks it). Cellpose's default per-image percentile normalisation of the 16-bit data. The six soma settings ("variants") were fixed in advance in `benchmark/config/pilot.yaml` under `cellpose.variants`.

| Choice | Options |
|---|---|
| Input | PC marker alone, or PC marker plus DAPI |
| Handling of the stack | Native 3D (`do_3D`, anisotropy 1.45), or 2D segmentation of each optical section joined across z at a stitching threshold of 0.25 |
| Expected diameter | 53 pixels (16.6 µm), or none |

The whole-crop Cellpose nucleus run used DAPI alone, the same handling of the stack as the soma run, and a diameter of 29 pixels. The whole-crop nucleus runs of both methods found only granule-cell nuclei (150–786 objects per crop), none linked to a PC soma.

**Shared soma clean-up.** Objects outside 300–10,000 µm³ deleted; objects touching the crop's x or y border removed.

**Shared nucleus step** (`benchmark/src/pilotbench/nuclei.py`; parameters in `benchmark/config/pilot.yaml` under `soma_nuclei`).

| Parameter | Value |
|---|---|
| Search region | Soma with holes filled plane by plane, then eroded by 1 µm in-plane |
| Smoothing of the PC marker | Gaussian, sigma 0.6 µm in x and y, 0.45 µm in z |
| Normalisation | Plane by plane, divided by the soma's own 75th percentile in that plane (removes the stack's intensity gradient in z) |
| Dark voxels | Below 0.6 of that value; chosen from 0.4, 0.5 and 0.6 on the tuning crops |
| Candidate | Largest dark 3D region |
| Accepted if enclosed | No more than 15% of its voxels on the in-plane rim of the search region |
| Accepted if the right size | Largest in-plane cross-section has an equivalent diameter of 5–14 µm |
| Accepted if dark enough | Median normalised intensity at most 0.7 of the rest of the soma |
| Rejected alternative | A threshold set by Otsu's method, because the hole is a small fraction of the soma and the cut fell near the soma median |
