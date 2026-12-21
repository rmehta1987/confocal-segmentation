# Survey: GitHub projects for segmenting low-intensity objects, applied to dim Purkinje-cell nuclei

Date: 2026-12-21. Two parallel searches (GitHub API, web, papers): (1) deep-learning segmentation and restoration tools; (2) neuroscience pipelines and classical/hybrid methods. Star counts and last-push dates are from the GitHub API on that day. Claims not re-read from source are marked (recalled); reasoning not yet tested on our data is marked (inferred).

## The problem

Purkinje-cell (PC) somata segment well from the PC-marker channel (zero-shot Cellpose-SAM, PC marker only; see `docs/results/`). Their nuclei are large, pale and euchromatic in DAPI, next to small bright granule-cell nuclei, and the PC marker also fills the nucleus. A whole-crop nucleus model or global threshold finds only granule nuclei. Stack: 1024 x 1024 x 28, 0.31 x 0.31 x 0.45 µm, uint16.

## Bottom line

- **Nothing does this out of the box.** No repository targets "dim nuclei among bright ones", no study was found that compares segmentation tools across controlled signal-to-noise levels, and no fluorescence PC nucleus tool exists (the only PC repo, `tanevskilab/purkinje_cell_segmentation`, is Cellpose-SAM on H&E).
- **This is a contrast and class-imbalance problem, not photon noise** (inferred): per-image normalisation is set by bright granule nuclei. Restricting the search to each soma and normalising there matters more than the choice of model. Denoisers (Cellpose3 restoration, Noise2Void/careamics, CARE) are a secondary bet.
- **Both searches converge on one first step:** a per-soma (object-relative) threshold of DAPI inside each eroded soma mask. PC cytoplasm carries almost no DAPI, so the pale nucleus should still be the locally bright class (inferred). This is the idea behind Allen Cell's "Masked Object" threshold and the 3D ImageJ Suite's iterative thresholding.

## Most worth trying, in order

| # | Approach | Repo(s) | Why | Cost |
|---|---|---|---|---|
| 1 | Per-soma relative threshold of DAPI (recipe below) | [aics-segmentation](https://github.com/AllenCell/aics-segmentation) `core/MO_threshold.py` (global then per-object Otsu); [3D ImageJ Suite](https://github.com/mcib3d/mcib3d-plugins) iterative thresholding; [scikit-image](https://github.com/scikit-image/scikit-image) | Directly addresses "dim relative to the image, bright relative to its own soma"; identical code for both methods keeps the benchmark fair | Hours; CPU; no annotation |
| 2 | Blob seed plus seeded watershed inside the soma | [MorphoLibJ](https://github.com/ijpb/MorphoLibJ), [Giani](https://github.com/djpbarry/Giani) (nucleus + cell from two channels), scikit-image LoG | Scale-based rather than intensity-based seeds | Hours |
| 3 | Small pixel classifier restricted to soma masks | [ilastik](https://github.com/ilastik/ilastik) (headless batch), [APOC](https://github.com/haesleinhuepf/apoc) (OpenCL) | Learns local texture, not absolute intensity (inferred); needs a few scribbled somata | ~1 day incl. labels |
| 4 | 3D nucleus model trained on weak, diffuse nuclear stain | [GoNuclear](https://github.com/kreshuklab/go-nuclear) (3D StarDist-ResNet / PlantSeg / Cellpose; MIT; bioimage.io weights; PMC11273294) | Only work found trained specifically on weak, diffuse 3D nuclei with nucleolar "holes"; plant tissue, so expect fine-tuning (inferred) | 1–2 days |
| 5 | Fine-tune a 3D model on a few annotated PC nuclei, soma channel as second input | [StarDist](https://github.com/stardist/stardist) 3D (best of 7 CNNs on low-SNR anisotropic nuclei in BlastoSPIM, PMC11574361), [nnU-Net](https://github.com/MIC-DKFZ/nnUNet) | Standard route if 1–4 fail | Days + annotation |

Lower priority: Cellpose3 restoration (Nat Methods 2025; authors warn it can invent features), [AnyStar](https://github.com/neel-dey/AnyStar) (zero-shot contrast-invariant StarDist-3D; TensorFlow 2.13 pin), [CellSeg3D](https://github.com/AdaptiveMotorControlLab/CellSeg3D) (self-supervised, cleared-brain nuclei at lower resolution), [BaSiCPy](https://github.com/peng-lab/BaSiCPy) flat-field correction across tiles (a pre-step, not a segmenter), [u-segment3D](https://github.com/DanuserLab/u-segment3D) (better 2D-to-3D consensus for Cellpose output).

Not relevant: Suite2p/CaImAn (need time series), cellfinder/ClearMap/CUBIC (cell centres at light-sheet scale), big-fish/RS-FISH (spots), QuPath/CellProfiler (2D in practice), Mesmer (2D, TensorFlow, gated weights), stale or archived research code (EmbedSeg, DenoiSeg, noise2self, Cellpose3D).

## Recipe to try first (sizes inferred, PC nucleus assumed 8–10 µm)

Applied identically to Fiji and Cellpose soma masks after the shared post-processing:

1. Smooth DAPI with a Gaussian, sigma 0.6 µm in x/y and 0.45 µm in z.
2. Exclude granule nuclei: whole-crop Otsu on DAPI, dilated by 0.6 µm; remove those voxels from consideration.
3. Erode each soma label by 1 µm.
4. Within each eroded soma, threshold DAPI per soma (Otsu of that soma's voxels, or median + 2 MAD).
5. Keep the largest component; close with a 1 µm ball; fill holes.
6. Accept if equivalent diameter is 6–12 µm and the centroid is at least 2 µm from the soma edge. No strict volume filter: the 12.6 µm stack truncates nuclei.
7. Fallback seed: LoG at sigma 2.5–3 µm on DAPI inside the soma, then watershed on the DAPI gradient.

Check on the tuning crops by eye first, then against ground truth once it exists.

## Notes

- One search reported the Cellpose-SAM weights as "reportedly CC-BY-NC"; the Hugging Face repo `mouseland/cellpose-sam` is tagged BSD-3-Clause (checked 2026-12-21, plan §4.3).
- Several repos are stale (aics-segmentation last push 2024-07, mcib3d-plugins 2022-10); copying the relevant function is safer than depending on them.
