# Scoping: cerebellum confocal segmentation workflow

Date: 2026-12-15. Status: draft for discussion with the researcher. Nothing has been run on the researcher's data beyond reading files and file headers.

How to read this document:

- **Verified** means measured or read directly from the files or code.
- **(inferred)** means a guess from the code or from general knowledge of the field. Every inferred item must be confirmed with the researcher before it drives a design choice.
- New to the project? Read [onboarding.md](onboarding.md) first.

---

## 1. Purpose and scientific goal

**Purpose of the engagement.** A biology lab has about 80 TB of confocal images of mouse cerebellum and wants cell-level measurements compared across genotypes and ages. The current workflow (ImageJ/Fiji macros plus Python scripts, run one file at a time on a Windows desktop) is too slow and has not yet reached the measurement stage. RCC is scoping how to improve the workflow so that it reaches the scientific goals. Running the existing macros unchanged on the cluster is not the aim.

**What is not in question.** Spreading the work across Midway3 (Slurm job arrays or a workflow tool) is straightforward. The open questions are which methods to use, how accurate they are, and what the science needs.

**The scientific goal: unknown.**

> **We do not know the project's hypothesis or main scientific goal.** No document, script, or conversation so far states what question the experiment is designed to answer or which result would answer it. Everything below about goals is reconstructed from the code and from one second-hand remark, so it is a guess. Until the researcher states the hypothesis and the per-animal readouts (questions S1 and S2), this scoping can only describe the options; it cannot choose between them. That includes which cells to segment, which channels and resolution to use, whether 2D is enough, what accuracy is good enough, and what data must be kept. **Getting the hypothesis and readouts from the researcher is the first deliverable, before any engineering.**

What the code and conversations suggest (none of it is a stated goal):

| Statement | Status |
|---|---|
| Segment cells in cerebellum sections and quantify them across genotypes and ages | Broad aim only; no hypothesis or readout is attached to it |
| Count and size Purkinje cells (PCs) in the PC band | Verified in code (macros exist; thresholds not finalised) |
| Measure "aggregates" in channel 3 inside PC cell bodies | Verified in code (threshold sweep only; no final measurement) |
| Outline the molecular layer, white matter, and PC band | Verified in code (ROIs are proposed and hand-reviewed; nothing is measured from them yet) |
| Statistics by genotype and age | Not started (no code) |
| "Tracking cells within the dendrites" is the goal of segmentation | Reported second-hand. **No code touches dendrites.** Whether dendrites matter at all should follow from S1 and S2 |
| The model is a polyglutamine-type disease affecting Purkinje cells | (inferred) from "BAC Q33" and a FLAG-tagged transgene; the disease is never named |

The most important gaps, in order:

1. **No known hypothesis or main goal.** Without it, every engineering choice in this document is provisional.
2. **The one reported goal (dendrites) and the code (cell bodies only) do not match.** Even the second-hand goal is not what has been built.

---

## 2. Current state

### What exists and works

| Item | Detail | Status |
|---|---|---|
| Raw data format | Olympus FV5000 `.oir` tiles: 1024x1024 px, 28 z-planes, 4 channels, 16-bit, ~255 MB each, 0.3107 µm/px | Verified on one slide |
| Acquisition plan file | `matl.omp2info` (XML) gives sections, outlines, grid size, and each tile's grid position | Verified |
| Focus selection | Macro 1 finds the sharpest z-range per section from the DAPI signal | Verified in code |
| Projection | Macro 2 flattens each tile to a 2D image over that z-range | Verified in code |
| Stitching | Macro 3 (v2) corrects shading and stitches tiles to one image per section. Logs cover 84 sections | Verified in code and logs |
| Stitch quality control | About 40 Python scripts measure seams, tile placement, and shading, plus a blind rating tool | Verified in code |
| Region outlines | Auto-proposed outlines reviewed by hand in Fiji | Verified (review macros exist; the proposal generator is missing) |
| PC ground truth | 4,149 hand-checked PCs (median area 216 µm², 5–95% range 110–459) | Verified as cited in a macro; the file `all_PCs.csv` is not in the folder |
| Midway3 | Fiji module opens `.oir` headless; Slurm array limit 65,533; GPU partitions exist | Verified |

### What is missing

| Gap | Why it matters |
|---|---|
| A defined list of per-animal measurements | Without it, there is no target for accuracy or for what data to keep |
| Any dendrite, molecular-layer, or synapse measurement | The stated goal is not implemented at all |
| A final segmentation method | Only threshold sweeps exist; no threshold was ever chosen for aggregates |
| Accuracy numbers for any method | Nobody knows how well the current macros count |
| Segmentation on the new stitches | Segmentation was developed on vendor (cellSens) stitches; six weeks then went into replacing those stitches |
| A sample sheet (animal -> genotype, age, sex, slide, section) | Needed for statistics and for balanced validation |
| Statistics | No code |
| Portability | All paths are Windows-specific; several imported modules and input tables are not in the folder |
| An inventory of the 80 TB | Unknown how much is raw tiles versus stitched files and exports |

---

## 3. Questions we need answered

### 3a. Science and biology

| # | Question | Why it matters / what it changes |
|---|---|---|
| S1 | **(Blocking: currently unknown.)** What is the hypothesis and main goal, and which comparison tests it (genotype, age, or their interaction)? | Sets which measurements matter and how small a difference must be detectable, which sets the accuracy target |
| S2 | What are the per-animal readouts? For example: PC count per mm of PC layer, PC soma size, aggregate count or area per PC, molecular-layer thickness, synaptic-marker extent | This list is the specification. Each readout implies a segmentation target, a channel, and a resolution |
| S3 | What does each channel show, for each experiment prefix (`40x_`, `60x_`, `60x_1_3x_`)? In particular, is 40x channel 3 VGLUT1 or aggregates/FLAG? The code says both in different places | Decides which channel feeds which measurement. A wrong assignment invalidates results |
| S4 | What are the genotype and age groups, and how many animals in each? Is sex recorded? Is there a sample sheet linking mouse ID to group? | Needed for statistics, for balanced ground truth, and to check for bias by group |
| S5 | Are WT;WT, WT;Het and WT;Homo truly one group, as one macro assumes? | Changes group sizes and the comparison |
| S6 | Which sections and lobules matter? All tissue, or specific lobules? Is there a matched anatomical level across animals? | Could cut the data to process by a large factor, and adds a lobule-annotation step |
| S7 | Is a 2D projection enough, or is 3D needed? Section thickness? Are cells counted once per section? | 3D changes the first read pass, storage, and every tool choice |
| S8 | Is the DAPI-based focus range correct for the structures of interest? Dendrites and puncta may be sharpest at a different depth than nuclei | May require a per-channel focus range, or keeping more z-planes |
| S9 | Are seamless stitched images a deliverable (for figures), or only a means to get measurements? | If only a means, stitching can leave the critical path (see section 4) |
| S10 | Do the different magnifications answer different questions (e.g. 40x for counts and layers, 60x 1.3x for aggregates)? | Sets which data each method must work on |
| S11 | Does the PC marker get dimmer in mutant or old animals? | If yes, a fixed brightness threshold undercounts in exactly the groups being compared (section 7) |
| S12 | Is there an accepted method in the lab or in prior papers that results must match? | Sets a comparison baseline and reviewer expectations |
| S13 | What is the deadline (paper, grant, thesis)? | Sets how much validation and automation is affordable |
| S14 | Were all slides imaged with the same settings within an experiment? The settings-audit scripts looked at this; what did they find? | Mixed settings break any fixed threshold and may need normalisation |

### 3b. Data

| # | Question | Why it matters / what it changes |
|---|---|---|
| D1 | What exactly is in the 80 TB: raw tiles, vendor-stitched files, 16-bit exports, projections, analysis folders? | The estimate of ~300,000 tiles and ~3,500 sections assumes all 80 TB is raw tiles. It may be much less |
| D2 | Where does all of it live now, and how will it reach Midway3? One slide is on Midway3 today, and only partly (2 of 4 sections; one of those incomplete) | Transfer time and method; whether to process in batches |
| D3 | How many slides and sections exist per experiment prefix? | Sizing, and choosing validation samples |
| D4 | How many tiles are zero-byte, incomplete, or flagged "needs retake"? | The code checks for all three, so they occur. The pipeline must report them, not fail |
| D5 | What are repeat cycles (`_Cycle_01`, `_Cycle_02`) and files with an extra `_0001` suffix (the code calls these "pre-projected")? Which copy is authoritative? | Avoids double counting or analysing the wrong copy |
| D6 | Is the raw data backed up elsewhere? Macro 1 wrote CSV files into the raw-data folders | Scratch is not backed up and is purged. Raw data should be read-only |
| D7 | What storage is available: project quota, scratch quota, retention? | Projections alone are ~2.5 TB under the all-raw assumption. 3D substacks would be far more |
| D8 | Where are the missing inputs: `all_PCs.csv`, the verified ROI files, `getzsumresults.csv`, `representative_images.csv`, the `_AUTO` ROI generator, `proto.py`, `eval3_lib.py`? | The first two are ground truth. The rest are needed to reproduce the current pipeline |
| D9 | Which images were the 4,149 PCs annotated on, and do the annotations exist as outlines or only as a size table? | Decides whether they can train or score a model directly, or only check sizes |
| D10 | Do vendor-stitched files exist for most sections, and are they trusted? | The vendor stitch of the sample section appears to be read only partially by Bio-Formats (section 10) |

### 3c. Engineering

| # | Question | Why it matters / what it changes |
|---|---|---|
| E1 | How fast can Midway3 read `.oir` tiles in parallel from scratch (tiles per second per core, and at what point the file system saturates)? | The estimate of about one day for the full read assumes ~1 GB/s. This is an assumption; a timing test on ~100 tiles settles it |
| E2 | What must the single read pass write so that the raw data never needs to be read again? | See decisions K1–K3 and K8. Getting this wrong means a second 80 TB pass |
| E3 | Can `.oir` be read from Python at scale (Bio-Formats through a Java bridge, or a native reader), or should Fiji headless do the read pass? | Fiji headless is verified to work. A Python reader would simplify the environment but is unverified |
| E4 | Can empty (background) tiles be detected cheaply and skipped? | Reduces compute and storage; grids are rectangular bounding boxes around irregular tissue |
| E5 | What intermediate format: one TIFF per tile, or a chunked array store (OME-Zarr)? | Affects file counts (300,000+ small files strain quotas), viewer support, and parallel access |
| E6 | Is segmenting per tile and mapping results to section coordinates accurate enough? | Requires tile positions good to a few pixels. The researcher's measured grid pitch suggests yes (to be checked) |
| E7 | How will shading correction be done without the BaSiC Fiji plugin (not installed on Midway3)? | Options: install the plugin in a user Fiji, or use the Python package (BaSiCPy). Shading matters for any brightness-based measure |
| E8 | Who reviews and annotates, with which tool, and how many hours are available? | Human time is the real bottleneck, not compute |
| E9 | Where does the researcher want to work day to day: the Windows desktop, Midway3 through Open OnDemand, or both? | Decides where interactive tools (napari, Fiji, ilastik) must run and how data moves |
| E10 | What provenance is required: which code version, parameters, and model produced each number? | Needed for a methods section and for re-runs after a method change |
| E11 | Which GPU partition and allocation can the lab use? | Needed for model fine-tuning; inference is light |

---

## 4. Key decisions that determine the engineering

| # | Decision | Options | What each option changes downstream |
|---|---|---|---|
| K1 | 2D or 3D | (a) 2D max projection. (b) Keep a 3D substack. (c) Full 3D | (a) ~8 MB/tile, ~2.5 TB total, fast 2D tools, overlapping cells merge. (b) roughly 10x more storage; allows 3D spot and nucleus detection. (c) no data reduction; 80 TB stays live; 3D models are slower and need 3D labels |
| K2 | How the z-range is chosen | (a) DAPI peak ±5 planes per section (current). (b) Per tile. (c) Per channel. (d) Keep all planes | (a) simplest, but fails on tilted sections and may miss dendrites or puncta. (b) handles tilt; the researcher already has a decision rule. (c) best focus per stain, but channels then come from different depths, so co-localisation needs care. (d) defers the choice at a storage cost |
| K3 | What the read pass keeps | Projections only; plus per-tile z-profiles for every channel; plus a substack; plus a downsampled overview | Anything not kept forces another pass over the raw data. Z-profiles for all channels are tiny and make K2 reversible. Recommended minimum: projections + all-channel z-profiles + overview |
| K4 | Segment per tile or on stitched images | (a) Per tile, then map to section coordinates and remove duplicates in overlaps. (b) On the stitched image | (a) parallel, small memory, stitching leaves the critical path; needs tile positions and an overlap rule; cells cut by a tile edge need handling. (b) simple coordinates and region outlines, but large images, stitching must finish first, and seams can create artefacts |
| K5 | Segmentation method for cell bodies | (a) Fixed threshold (current). (b) Pretrained deep-learning model. (c) Fine-tuned model | (a) no training, but sensitive to brightness and likely biased by genotype. (b) no training, needs validation only. (c) best accuracy; needs labels, a GPU, and model version control |
| K6 | Method for regions and texture (molecular layer, dendrites, white matter) | (a) Hand-drawn. (b) Auto-proposed then reviewed (current). (c) Pixel classifier (ilastik/Labkit). (d) Trained segmentation network | Hand work per section is the bottleneck at ~3,500 sections. (c) needs a few scribbles and scales well. (d) needs more labels but is the most consistent |
| K7 | Method for aggregates and puncta | (a) Threshold sweep (current). (b) Classical spot detection (Laplacian of Gaussian). (c) Learned spot detection (Spotiflow) | (a) has no defined answer. (b) is transparent and fast but needs a size and contrast setting. (c) is more robust to background but needs validation on this stain |
| K8 | Which channels and magnifications to process | All; or only those a readout needs | Fewer channels means less storage and time, but dropping a channel in the read pass is irreversible without another pass |
| K9 | Intensity normalisation | None (absolute 16-bit values); per-section normalisation; shading correction per tile | Absolute thresholds break when stitching or shading changes (already the case here). Normalisation makes methods portable across slides but can hide real brightness differences between genotypes |
| K10 | Role of stitching | (a) Required for every section. (b) Only for figures. (c) Not needed | (a) keeps a slow, fragile step on the critical path. (b) and (c) need K4(a) |
| K11 | Scope of the first full run | All data; or a balanced subset per genotype and age | A subset gives results sooner and limits rework if a decision changes |
| K12 | Orchestration | Slurm arrays with a manifest; or a workflow tool (Snakemake or Nextflow) | Arrays are enough for one or two stages. A workflow tool earns its keep with several stages, partial re-runs, and provenance |

---

## 5. Engineering needs

### 5.1 Compute and storage

- **One read pass over the raw data.** Reading and decoding `.oir` dominates the cost and is the same for any algorithm (ImageJ and Python both decode through Bio-Formats). The current workflow reads everything twice, serially, loading full stacks, from a desktop disk. The macro's own estimate is 13 MB/s, which is about 70 days for 80 TB. The fix is a single parallel pass that writes everything later steps need (decision K3) and skips background tiles.
- **Data reduction.** A projection is ~8 MB per tile against ~255 MB raw. After the read pass, all work runs on ~2.5 TB or less (assuming all 80 TB is raw tiles).
- **Throughput target.** About one day for the read pass at ~1 GB/s aggregate. This is an assumption to be measured (question E1).
- **GPU.** Needed for fine-tuning and convenient for inference. Inference is light: roughly 0.1–0.5 s per 1024² tile, so hours for 300,000 tiles (typical figures for these tools, not measured here).
- **Environment.** System Python is 3.8 and too old. Use the pattern already used for other RCC projects on Midway3 (verified: the modules exist):
  - `module load python/miniforge-25.3.0`, then `eval "$(mamba shell hook --shell bash)"` and `mamba activate <project folder>/.env`, a project-local environment whose versions are pinned in an environment file kept in this repository.
  - Put those lines in one sourced script (`scripts/_hpc_env.sh`) that every Slurm script sources, instead of repeating them. It should stop with an error if `CONDA_PREFIX` is not the project environment, so jobs never silently fall back to the system Python. Passing `gpu` also runs `module load cuda/12.9`.
  - Fiji is a separate module (`fiji/20260307-1417`, the default); the BaSiC plugin needs a user copy of Fiji (question E7).
- **Scheduling.** Slurm arrays driven by a manifest of tiles or sections. The read pass is CPU work (other RCC projects use the `caslake` partition); fine-tuning and inference go to a GPU partition, either the shared `gpu` partition (4 GPUs per node) or a lab-owned one (question E11). Limits are ample (array size 65,533; 50,000 jobs). Group many tiles per array task to avoid tens of thousands of tiny jobs.
- **Provenance and restart.** A manifest listing every tile with its status; outputs written under a temporary name and renamed on success (the researcher's job-list macro already does this); skip finished work on re-run; record code version, parameters, and model with each output.
- **Raw data is read-only.** No step may write into the raw folders (macro 1 currently does).

### 5.2 Software and tools

| Need | Candidates | Note |
|---|---|---|
| Read `.oir` | Fiji headless with Bio-Formats 8.1.1 | Verified on Midway3 |
| Tile positions | `matl.omp2info` grid plus the researcher's measured pitch | Stage metadata says 10% overlap; the measured step implies ~5% |
| Shading correction | BaSiC (Fiji plugin or BaSiCPy) | Plugin not in the Midway3 Fiji module |
| PC cell bodies, nuclei | Cellpose-SAM, StarDist (nuclei), micro-SAM, CellSAM | See section 7 |
| Layers, dendrite mask | ilastik or Labkit pixel classifier | Trained from a few scribbles |
| Aggregates, puncta | Laplacian-of-Gaussian spot detection; Spotiflow | |
| Annotation and review | napari (with micro-SAM), Fiji, QuPath | Must run where the researcher works (question E9) |
| Statistics | R or Python mixed-effects models | Animal is the unit of analysis, not the cell |

### 5.3 Validation and ground truth

- A fixed, versioned ground-truth set, split into tuning and held-out test images, balanced across genotype and age.
- A scoring script that reports the same numbers for every method (section 7).
- Tiles and sections held out by animal, so that a model is never tested on an animal it was tuned on.

### 5.4 Human-in-the-loop steps

| Step | Today | Target |
|---|---|---|
| Region outlines (PC band, molecular layer, white matter) | Reviewed by hand per section | Automatic, with review of flagged sections only |
| Threshold choice | By eye per group | Removed, or replaced by a validated model |
| Stitch quality rating | Blind rating by eye | Automatic metric with spot checks; optional if stitching leaves the critical path |
| Ground-truth annotation | 4,149 PCs done | A few dozen more tiles, once |
| Final quality control | None defined | A contact sheet per section with outlines overlaid; reviewer flags failures |

---

## 6. Science and biology needs

| Need | From whom | Detail |
|---|---|---|
| Readout list | Researcher and PI | Answers S1 and S2. One page is enough |
| Channel and marker table | Researcher | Per experiment prefix, with antibody and fluorophore. Resolves the 40x channel 3 conflict |
| Sample sheet | Researcher | Mouse ID, genotype, age, sex, slide, section, experiment prefix |
| Existing annotations | Researcher | `all_PCs.csv`, PC outlines if they exist, verified region ROIs |
| New annotations | Researcher or a trained lab member | A few dozen tiles balanced across genotype and age, including the dimmest mutant tissue. If dendrites are in scope: a small set of dendrite or puncta labels |
| Agreement between annotators | Two lab members | A small overlap set annotated twice. Sets the ceiling for any method's accuracy |
| Statistics design | Researcher, PI, optionally a statistician | Unit of analysis (animal), how sections and lobules are nested, which comparisons, multiple-testing plan |
| Anatomical rules | Researcher | Which lobules; how to treat damaged or folded tissue; exclusion criteria fixed in advance |
| Acceptance criteria | Researcher and PI | What count error is tolerable given the expected effect size |

---

## 7. Method options and the validation plan

### 7.1 When each kind of method works

| Method family | Works well when | Struggles when |
|---|---|---|
| Fixed threshold + particle analysis (current) | Objects are large, separate, and evenly bright | Objects touch, brightness varies between samples, background is busy |
| Pretrained deep-learning segmentation (Cellpose-SAM, StarDist, micro-SAM, CellSAM) | Objects look like typical cells or nuclei | Unusual shapes or stains; must be checked on this data |
| Fine-tuned deep learning | A modest set of labels exists (it does here) | Labels are unbalanced across groups |
| Pixel classifier (ilastik, Labkit) | Regions are defined by texture (layers, dendrites) | Separate instances are needed |
| Spot detection (LoG, Spotiflow) | Small bright puncta | Dense or irregular aggregates |

The many threshold and circularity sweeps in the researcher's macros are a sign that thresholds are struggling on this data.

"Training" here is mostly validation plus light fine-tuning. The 4,149 hand-checked PCs and the verified region outlines can serve as labels if they exist as outlines (question D9).

### 7.2 The key bias risk

In many polyglutamine ataxia models, the usual Purkinje-cell marker (calbindin) becomes dimmer in diseased cells. This is a general observation from the field, **not verified in this data**, and the marker identity is itself inferred. If it holds here, a fixed brightness threshold will miss more PCs in mutants than in controls. The method's error would then line up with genotype, and a counting artefact would look like cell loss. Any method must therefore be tested for error by genotype and by age, not just on average.

The current thresholds are also absolute 16-bit values tuned on vendor-stitched images, so they probably need recalibration on the new stitches regardless.

### 7.3 Validation plan: a direct comparison

The lab is well placed to run this.

- **Ground truth:** the 4,149 hand-checked Purkinje cells, plus a few dozen newly annotated tiles balanced across genotype and age.
- **Methods:**
  - a. Their current macro.
  - b. Cellpose, pretrained.
  - c. Cellpose fine-tuned on their labels.
  - d. A pixel classifier (ilastik or Labkit) for the dendrite and layer masks.
- **Scores:**
  - How many cells each method finds and misses (precision and recall at a standard overlap cutoff).
  - Count error per section.
  - Agreement on cell size.
  - Whether the errors differ by genotype or age. That last one matters most.

Additions that cost little: score two human annotators against each other on the same tiles (the ceiling), and hold out test tiles by animal.

---

## 8. Vision-language models vs specialised segmentation models

**Question.** Could an open vision-language model (VLM) fine-tuned on microscopy do this segmentation and counting, in place of specialised models? This concerns open models that take an image plus text, not commercial chat assistants.

**Short answer.** The evidence found supports the working belief: as of late 2026, specialised segmentation models are the right tool for dense, pixel-accurate segmentation and counting, and VLMs are not competitive for that job. One caveat: no published head-to-head benchmark of a fine-tuned VLM against Cellpose or micro-SAM on cell counting was found, so the conclusion rests on indirect evidence.

**Evidence:**

| Finding | Source |
|---|---|
| A 2026 benchmark of cell segmentation models found Cellpose-SAM and a micro-SAM variant "consistently among the best". CellSAM ranked below them but above general-purpose SAM and SAM3. SAM3 with text prompts "performed well – though not yet competitive with domain-specific foundation models", depended heavily on the wording of the prompt, and did not recognise the term "nucleus" | [Archit & Pape, MIDL 2026](https://arxiv.org/abs/2603.17845) |
| "Vision–language models trained on natural images do not contain sufficient microscopy-specific knowledge". Microscopy-specific VLMs "have begun to appear" but "remain weak at perception tasks" | [Teuber et al., 2026 preprint](https://arxiv.org/abs/2603.19802) |
| Eight VLMs tested on cell detection (bounding boxes, not outlines): weak with no examples; better with a few examples, with little gain past six. The best results came from a hybrid: a conventional detector finds cells and the VLM classifies them | [Ganguly et al., 2025 preprint](https://arxiv.org/abs/2511.05565) |
| General VLMs can describe microscopy images, but performance "is not close to that of a domain expert" and degrades with defects and overlapping objects | [Verma et al., 2024 preprint](https://arxiv.org/abs/2405.00876) |
| Fine-tuned VLMs for detection and counting in medical images exist (endoscopy, sperm cells), which shows the approach is being tried. Dense-scene accuracy was not verified from the source | [Point, Detect, Count, 2025 preprint](https://arxiv.org/abs/2505.16647) |
| Text prompts for segmentation are fragile in biomedical images: specialised terms often fail, and equivalent wordings give different masks | [histopathology study, 2026](https://arxiv.org/abs/2604.18225); [nuclei study, 2026](https://arxiv.org/abs/2603.06384) |

**Why VLMs fit poorly here.** A VLM produces text, or a handful of boxes or masks through an attached decoder. A tile here holds many touching cells, and the measurement needs every outline. VLM outputs are also harder to make repeatable, which matters when comparing genotypes.

**Where they could help:** sorting images for quality (out of focus, folded tissue, empty tile), image-level labels, speeding up annotation, and classifying objects that a specialised model has already segmented.

**The specialised tools exist as described:**

| Tool | What it is | Reference |
|---|---|---|
| Cellpose-SAM | Cellpose with a pretrained SAM image encoder; current general-purpose cell segmentation model; supports fine-tuning and 3D. Preprint only, as far as found | [Pachitariu, Rariden & Stringer, bioRxiv 2025](https://www.biorxiv.org/content/10.1101/2025.04.28.651001.full.pdf); [code](https://github.com/mouseland/cellpose) |
| micro-SAM (µSAM) | Segment Anything fine-tuned for light and electron microscopy, with a napari tool for interactive annotation | [Archit et al., Nature Methods 2025](https://pmc.ncbi.nlm.nih.gov/articles/PMC11903314) |
| CellSAM | A cell detector that supplies box prompts to a SAM-based mask decoder | [Marks et al., Nature Methods 2025 (PMC)](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12695629/) |
| Spotiflow | Deep-learning spot detection for fluorescence microscopy, 2D and 3D, with a napari plugin | [Dominguez Mantes et al., Nature Methods 2025](https://fis.tu-dresden.de/portal/en/publications/spotiflow(6a8df3dd-82e1-4d9e-84c9-a88649d465f5).html) |

Journal volume and page details for CellSAM and Spotiflow came from search summaries and were not checked on the publisher pages.

**Recommendation.** Do not include a VLM in the benchmark. Revisit only if a quality-triage or annotation-assist need appears.

---

## 9. Proposed phases and deliverables

Effort figures are rough working estimates in staff time. They assume the researcher is available for questions and that data access is in place. No figure is given where it depends on unanswered questions.

| Phase | Work | Deliverable | Rough effort | Depends on |
|---|---|---|---|---|
| 0. Alignment | Meet the researcher; get the hypothesis and main goal in writing; answer sections 3a and 3b; collect sample sheet, marker table, annotations | Written hypothesis and main goal; signed-off readout list and marker table; decisions K1, K2, K10 made | 1–2 meetings | Researcher availability |
| 1. Inventory and timing | List the 80 TB by type; count sections, tiles, empty and zero-byte files; time parallel `.oir` reads on ~100 tiles | Data manifest; measured read rate; revised time and storage estimate | About 1 week | Access to where the data lives |
| 2. Pilot read pass | Build the read-once step on a balanced subset (a few slides per group); write projections, z-profiles, overviews | Reduced pilot dataset; restartable array job | 1–2 weeks | Decisions K1–K3 |
| 3. Benchmark | Run the validation plan in section 7.3 on the pilot data | Accuracy table by method, genotype, and age; chosen method per readout | 2–4 weeks, driven by annotation time | Ground truth (D8, D9), new annotations |
| 4. Region and dendrite methods | Automate layer outlines; build whatever the readouts (S2) require | Automatic outlines with a review step; dendrite-related readout if in scope | Not estimated: depends on S1 and S2 | Phase 0 |
| 5. Full run | Read pass on all data; segmentation; quality-control sheets | Per-cell and per-section tables for all data; flagged failures | Compute is days; elapsed time is set by data transfer and review | Phases 1–4 |
| 6. Statistics and handover | Per-animal summaries; statistical models; documentation; training | Results tables and figures; documented, version-controlled pipeline the lab can re-run | 1–2 weeks | Sample sheet, statistics design |

Phases 1 and 2 can start before every science question is closed, provided the read pass keeps enough to keep decisions K1 and K2 reversible on the pilot subset.

---

## 10. Risks

| Risk | Consequence | Mitigation |
|---|---|---|
| Goal mismatch: dendrites are the goal but all work targets cell bodies | Effort goes into the wrong measurement | Resolve S1 and S2 before choosing methods |
| Genotype-dependent counting bias from brightness thresholds | A false biological finding | Score errors by genotype and age; prefer methods that do not rely on absolute brightness |
| Read pass discards something needed later (z-planes, a channel) | A second pass over 80 TB | Decide K1–K3 first; keep z-profiles for all channels; pilot on a subset |
| Channel identities wrong or inconsistent across experiments | Invalid results | Written marker table from the researcher |
| Ground truth not balanced across groups | Model works best on the groups it saw | Annotate the dimmest mutant and oldest tissue deliberately |
| Ground-truth files cannot be found, or exist only as size tables | Benchmark delayed; more annotation needed | Ask early (D8, D9) |
| The 80 TB is not what was assumed | Estimates off by a large factor either way | Phase 1 inventory |
| Vendor-stitched `.oir` read incorrectly | Wrong image used silently. Bio-Formats reports the sample stitch as 11154x3550 px, while its size and grid imply ~13,000 rows | Do not rely on `Stitch_*.oir`; use tiles plus the grid |
| Stitching remains on the critical path | Continued delay; six weeks already spent | Segment per tile (K4a) unless stitches are a deliverable |
| Scratch purge or accidental writes to raw data | Data loss | Read-only raw data; confirm a backup exists; keep derived data on project storage |
| Human review does not scale to ~3,500 sections | Pipeline stalls at outlines | Automate outlines; review only flagged sections |
| Acquisition settings differ between slides | Thresholds and brightness measures not comparable | Use the settings-audit results; normalise or stratify |
| The researcher's Windows workflow and the cluster workflow diverge | Two pipelines, neither trusted | Agree where interactive work happens (E9); one code base |
| Pretrained models fail on PC shapes or on aggregates | More annotation and fine-tuning than planned | The benchmark reveals this early, on a small set |
