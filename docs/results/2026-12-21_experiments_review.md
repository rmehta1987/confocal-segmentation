# Review of the pilot experiments so far: what worked, what did not, and what to try next

*21 December 2026. Covers every experiment run for the Fiji versus Cellpose-SAM pilot up to this date. No cells have been outlined by hand yet, so every judgement below comes from counting objects and inspecting outlines by eye on the two tuning crops. The five test crops have not been segmented. Job IDs, commits and parameter values are in `docs/pilot_benchmark_plan.md` (section 10) and `benchmark/config/pilot.yaml`.*

## Summary

The pilot set out to compare a classical Fiji pipeline with the foundation model Cellpose-SAM for outlining Purkinje-cell (PC) bodies (somata) and their nuclei in 3D confocal stacks, and to link each nucleus to its soma.

For **somata**, the main result is clear on the tuning crops. Cellpose-SAM, used zero-shot (without training on our data), outlines PC somata cleanly once it is given the PC-marker channel alone, and processing each optical section in 2D and joining the outlines in depth is as good by eye as full 3D at one-tenth of the run time. Fiji, at its defaults and across a grid of eight settings fixed in advance, either picks up dendrite fragments or loses somata; its best setting comes closer but still misses and merges cells.

For **nuclei**, neither method's whole-crop nucleus segmentation finds PC nuclei; both find only granule-cell nuclei. A shared step that looks for the nucleus inside each soma, as a dark hole in the PC marker, works where the nucleus is visible, which is about half of the somata on the standard crop and few on the hard crop. In many hard-crop cells the PC marker fills the nucleus and only a nucleolus-sized spot is visible, so the nucleus boundary cannot be seen by any method or annotator. What should count as a PC nucleus is now the main open question, and it is one for the researcher rather than for tuning.

None of this is yet a measured accuracy. The next decisive step is hand annotation of the test crops.

## 1. Data and computing: what we learned before segmenting

| Finding | Consequence |
|---|---|
| Each raw tile is 1024 x 1024 pixels x 28 optical sections x 4 channels, 16-bit, voxel 0.31 x 0.31 x 0.45 µm. Intensities reach 65,535, so the data are not 12-bit as first assumed | Any fixed threshold carried over from older 12-bit macros would be wrong; both pipelines use automatic or relative thresholds only |
| The stack is 12.6 µm deep, less than a PC soma (about 17 µm) | Every soma is cut off at the top or bottom of the stack; many nuclei lie partly or entirely outside it. This shaped most later choices |
| The map files describe a four-slide imaging session (sections G001–G004, 353 tiles). Only section G003 (98 tiles) is complete on Midway3; 21 of 77 G001 tiles are present | All work uses G003. "One section" is 98 tiles, which matters for cost projections |
| The vendor's stitched file (`Stitch_A01_G003.oir`, 32.7 GB) is misread by Bio-Formats 8.1.1, and the map image (`Map_A01.oir`) cannot be opened | All work uses raw tiles. Tiles carry no X/Y stage positions; the nominal 10% overlap disagrees with the measured ~5% (about 16 µm) |
| A whole-section overview built from per-tile max projections matches the researcher's own image of G003 | Tile placement and orientation are verified; the overview was used to place the crops |
| The researcher's 66 overview images (27 experiments) show large differences in staining and quality between sections, and a second magnification (60x x 1.3) | Settings chosen on G003 may not transfer to other sections or to 60x |
| Headless Fiji needed three workarounds (images handed over from Python, a forced exit because the program did not quit, and a label-type conversion), plus an older launcher | Fiji runs reliably headless on Midway3 |

## 2. Experiments, in the order they were run

| # | Experiment | Question | Result | Verdict |
|---|---|---|---|---|
| 1 | Smoke tests of both pipelines on one crop | Do the pipelines run end to end and write the agreed outputs? | Both run and write all outputs. The crop, chosen blind, turned out to contain no PC somata; Cellpose returned only tiny fragments | Plumbing works; the crop tested nothing biological |
| 2 | Independent code review (two reviewers) | Is the benchmark code fair and correct? | About a dozen problems fixed, among them a decision-rule rounding error, a Fiji cost projection that assumed 8 cores (it uses about 1.3), and a size filter applied to Fiji only | Worked; both methods now share one post-processing path |
| 3 | Seven crops placed on the PC layer and labelled before any segmentation | Can tuning and test crops be fixed without bias? | Two tuning crops (one standard, one hard) and five test crops, from different tiles, committed before any of them was segmented | Worked |
| 4 | Both methods at default settings on the tuning crops | How far apart are the methods before any adjustment? | Fiji kept 11 / 12 somata (standard / hard) with dendrite fragments and merged pairs. Cellpose given PC marker + DAPI outlined about 1,100 granule cells per crop and no PC somata | Fiji reasonable; Cellpose failed |
| 5 | Six Cellpose settings fixed in advance: input channels x 3D or 2D x diameter | Why did Cellpose fail, and does a different setting fix it? | Every setting given the PC marker alone outlined the PC somata cleanly (6–8 / 14–15 kept) and separated touching cells. PC + DAPI still outlined granule cells. 2D + joining in depth took about 48 s per crop against 450–640 s for 3D, with outlines that look the same. Passing the expected diameter made little difference | Worked: the input channel, not the model, caused the failure |
| 6 | Whole-crop nucleus segmentation by both methods (from DAPI) | Can PC nuclei be found the usual way? | 150–786 objects per crop, all granule-cell nuclei; none linked to a PC soma | Did not work |
| 7 | "PC nucleus = the DAPI-bright region inside the soma" (the approach suggested by the literature survey) | Is the PC nucleus brighter in DAPI than the surrounding cytoplasm? | No. The DAPI-bright voxels inside a soma coincided with the brightest PC-marker voxels (in one soma measured, median PC marker 17,155 inside the DAPI-bright region against 4,798 outside), i.e. the cytoplasm. The nucleus, where visible, is a dark hole in the PC marker and is dim in DAPI, often with one bright DAPI dot | Did not work; the assumption was wrong for these data |
| 8 | A shared nucleus step: find the enclosed dark region of the PC marker inside each soma | Can the dark hole be found reliably? | Three versions on the tuning crops (below). Final version finds a nucleus in 5 of 11 Fiji somata and 4 of 8 Cellpose somata on the standard crop, and 2 of 12 and 4 of 14 on the hard crop, in about 3 s per crop | Partly worked (see section 4) |
| 9 | Eight Fiji soma settings fixed in advance: threshold method x 3 µm opening x watershed setting | Does Fiji improve with the obvious adjustments? | The default setting was reproduced exactly. Li threshold with opening was the best (10 / 9 somata kept, dendrites mostly gone) but misses several somata and merges some pairs; other settings lost somata or added dendrites (section 4) | Partly worked; Fiji still behind Cellpose by eye |
| 10 | Assessment of "stitching" for Cellpose (literature, Cellpose source, checks on existing outlines) | Should tiles be stitched, and is joining 2D outlines in depth sound? | Tile stitching is not needed for the pilot; for whole sections, tile positions are needed but not a stitched image. Joining in depth is sound: outlines of the same cell overlap by a median 0.93 between sections, different cells at most 0.11, and the cut-off of 0.25 sits in that gap | Worked; five follow-ups filed as GitHub issues #1–#5 |

### How the nucleus step changed (experiment 8)

| Version | Change and reason | Somata with a nucleus, standard / hard crop (Fiji; Cellpose PC only, 2D) |
|---|---|---|
| 1 | Otsu threshold of the PC marker inside each soma | Fiji 0 / 0; Cellpose 0 / 6 |
| 2 | Each optical section compared with the soma's own brightness in that section, because the dimmer top sections were being called "dark" as a whole | Fiji 1 / 0; Cellpose 3 / 2 |
| 3 | Otsu replaced by a fixed cut-off (0.6 of the soma's 75th percentile), because Otsu split each soma near its median; 0.4, 0.5 and 0.6 tried | Fiji 5 / 2; Cellpose 4 / 4 |

These counts were used to choose the step's settings, so they are likely to be optimistic.

### The Fiji grid (experiment 9)

| Fiji setting | Somata kept, standard / hard | With a nucleus | What the outlines show |
|---|---|---|---|
| Otsu, no opening, dynamic 2 (default) | 11 / 12 | 5 / 2 | Most somata, plus dendrite fragments and merged pairs |
| Otsu, no opening, dynamic 4 | 3 / 11 | 3 / 3 | Neighbours merge; merged objects exceed the volume limit and are deleted |
| Otsu, 3 µm opening (dynamic 2 or 4) | 2 / 3 | 0 / 0 | Somata eroded to small cores |
| Li, no opening, dynamic 2 | 20 / 25 | 1 / 5 | Large networks of dendrites and neuropil |
| Li, no opening, dynamic 4 | 6 / 9 | 0 / 2 | As above, with more merging |
| Li, 3 µm opening, dynamic 2 | 10 / 9 | 2 / 1 | Best Fiji setting: clean soma outlines, but misses several somata, merges some pairs, keeps small dendrite pieces |
| Li, 3 µm opening, dynamic 4 | 10 / 8 | 2 / 1 | Almost the same |

For comparison, Cellpose given the PC marker alone (2D, diameter 53 px) kept 8 / 14 somata, with a nucleus found in 4 / 4.

![Fiji grid, standard crop](figures/fiji_grid_standard_crop.png)

![Fiji grid, hard crop](figures/fiji_grid_hard_crop.png)

**Fiji grid figures.** One optical section of the standard tuning crop (top; section 6) and the hard tuning crop (bottom; section 9). Panel a is the image (PC marker green, DAPI magenta); panels b–i are the eight Fiji settings, with somata outlined in yellow and nuclei from the shared nucleus step in cyan. Counts in the panel titles cover the whole 3D crop.

## 3. What worked

- **Giving Cellpose-SAM only the PC-marker channel.** This single change turned a failure into the best soma outlines in the pilot. Cellpose-SAM cannot be told which channel shows nuclei, so with DAPI present it segments the thousand or so bright granule cells instead of the ten or so PCs.
- **2D segmentation joined in depth instead of full 3D.** Same outlines by eye, about 48 s instead of about 450 s per crop. Full 3D suffers because the stack is thinner than a soma: Cellpose rescales it to 22 pixels deep while a soma is about 30 pixels across.
- **Fixing settings and crops in advance.** Both setting grids and all seven crops were written into the configuration before anything was run on them, and the test crops remain untouched. This keeps the later comparison honest.
- **One shared post-processing path.** Volume filter, edge removal, the nucleus step and linking are identical for both methods, so differences come from the segmenters alone.
- **Looking at the data before trusting a recipe.** Measuring inside the somata overturned the "DAPI-bright nucleus" assumption before it was built into the pipeline.
- **Reproducibility.** Re-running the Fiji default inside the grid gave identical counts.

## 4. What did not work, and why

- **Cellpose with PC marker + DAPI.** It segments granule cells (experiments 4–5). Not fixable by settings; avoided by giving it the PC marker alone.
- **Whole-crop nucleus segmentation.** Both methods find only granule-cell nuclei, which are small, bright and numerous; PC nuclei are large and pale, and a whole-image brightness range set by granule cells leaves them below threshold.
- **Finding the PC nucleus as the DAPI-bright region of the soma.** The bright region is the cytoplasm, not the nucleus. One possible explanation is that PC-marker signal bleeds into the DAPI channel; this is unverified.
- **Otsu thresholds inside a soma.** The nucleus is a small part of the soma, so Otsu splits the soma near its median instead of at the hole.
- **The nucleus step on the hard crop.** Many somata there show only a dark spot about 3 µm across, the size of a nucleolus, with a bright DAPI dot; the PC marker fills the rest of the nucleus, so there is no boundary to find. This is a limit of the staining or imaging, not of the method.
- **Fiji's 3D opening.** A 3 µm ball is 7 optical sections deep. Because every soma is already truncated in depth, the opening erodes the somata themselves when combined with Otsu. With the lower Li threshold the somata are larger and survive, which is why Li with opening is Fiji's best setting. The opening also costs about 5 minutes per crop against about 40 s without it.
- **A higher watershed setting in Fiji.** It merges touching somata into objects larger than the 10,000 µm³ limit, which are then deleted.

## 5. Problems still open

- **What counts as a PC nucleus.** Score an outline only where the nuclear boundary is visible, or score a position (for example the nucleolus-associated DAPI dot) that links each soma to its nucleus. This decides how the nucleus ground truth is drawn.
- **No ground truth.** Every judgement so far is by eye on two crops containing about 20–25 PCs.
- **Which Cellpose and Fiji settings to freeze for the test crops.** Leading candidates: Cellpose PC marker only, 2D, diameter 53 (`pc2d_d53`); Fiji Li threshold with 3 µm opening, dynamic 2 (`li_o3_d2`).
- **Hidden losses in post-processing.** The volume filter removes most raw objects (for example 33 of 52 Cellpose objects on the hard crop), and Cellpose's raw outlines are not saved, so what was removed cannot be checked (issue #1). Pieces of one soma split in depth could also pass the filter (issue #2).
- **One section, one animal.** External validity is weak; other sections and 60x images look different.
- **Researcher questions** still unanswered, notably the PC marker's identity and whether it fills the nucleus (Q1), the expected nucleus size and appearance (Q3), what the nucleus measurement is for (Q4), whether 3D is needed (Q5) and who can annotate (Q8); see the plan, section 9.

## 6. What could be attempted next

| Idea | What it would test | Cost | Notes |
|---|---|---|---|
| Decide the nucleus definition with the researcher | Everything downstream for nuclei | A conversation | Blocks the nucleus ground truth |
| Annotate the five test crops in 3D, blind to all method outputs | Real accuracy for somata, nuclei and links | The main cost of the pilot; hours per crop | The decisive step; needs Q8 answered |
| Freeze one setting per method, then run each once on the test crops | The actual head-to-head | Minutes of compute | Only after annotation |
| Fiji: opening applied to each optical section separately (2D) instead of a 3D ball | Whether Fiji can remove dendrites without eroding somata in depth | Minutes; one new setting | Not in the pre-registered grid, so it must be added and reported as a new setting |
| Fiji: other thresholds (e.g. Triangle, Huang) or a per-soma size and shape filter | Whether Fiji's soma recall can approach Cellpose's | Minutes per setting | Same caveat: declare before running |
| Cellpose: joining cut-off 0.15 / 0.25 / 0.4 | Robustness of the depth joining | About 1 GPU-minute each | Issue #4 |
| Save raw outlines; add a check that merges or flags pieces of one soma split in depth | Whether post-processing hides errors | About half a day of code | Issues #1, #2 |
| Nucleus step alternatives: a small pixel classifier (ilastik) inside each soma, or a 3D model trained on weak, diffuse nuclei (GoNuclear) | Whether nuclei can be found where the dark hole is faint | One to two days | From the low-intensity survey (`docs/low_intensity_segmentation_survey.md`) |
| Fine-tune Cellpose-SAM on about 150–200 hand-drawn PC outlines | Whether training improves on zero-shot | A few annotation hours; under one GPU-hour | Only if zero-shot falls short on the test crops; report as a separate method |
| Add crops from other sections (G001, ideally other animals) | Whether settings transfer | Extraction is quick; annotation is not | Needs confirmation that each section is a different animal |
| Time one full tile per method | Real cost per tile and for the whole project | One run each | Current project estimates are extrapolated from 512 x 512 crops |
| Tile positions by registration, then per-tile segmentation with de-duplication in the overlaps | Whole-section counts | Days | Only if a method is adopted for production; issue #5 |
| Flat-field (shading) correction across tiles | Dimming toward tile edges | Hours | A pre-processing step, useful before production |

## 7. Where the evidence is

| Item | Location |
|---|---|
| Run log with job IDs | `docs/pilot_benchmark_plan.md`, section 10 |
| Interim report on the tuning crops | `docs/results/2026-12-21_tuning_crop_results.md` |
| Literature reviews | `docs/vfm_pc_research.md`, `docs/low_intensity_segmentation_survey.md` |
| Settings, grids and crops | `benchmark/config/pilot.yaml` |
| Follow-up issues | GitHub issues #1–#5 |
| Outputs | `/scratch/midway3/mehta5/confocal_pilot/results/<method>/<crop>/` (scratch is purged; not backed up) |
