# Pilot benchmark: Fiji vs. Cellpose-SAM for 3D Purkinje somata and nuclei

Code for [docs/pilot_benchmark_plan.md](../docs/pilot_benchmark_plan.md). Read the plan first. **Current phase: setup and smoke tests only.** There is no 3D ground truth yet, and no benchmark result exists. Do not run steps 3–4 on test crops, and do not quote any timing from a smoke run.

Jobs may run **only** on `midway3-0282` (GPU, reservation `mehta5_206`) or the `amd` partition (CPU). The sbatch files already set these flags.

## Layout

```
benchmark/
  config/pilot.yaml           every path, channel, size, parameter and the crop list
  env/create_env.sh           builds the .confocal mamba env (python 3.12, openjdk 21, pip layer)
  env/requirements.txt        pinned pip layer (torch 2.14.1+cu126, cellpose 4.2.1.1, ...)
  env/environment.lock.yml    exact resolved env, written by create_env.sh
  env/requirements.lock.txt   exact pip freeze, written by create_env.sh
  env/_hpc_env.sh             sourced by every job: activates the env, moves all caches off $HOME
  env/setup_tools.sh          bftools 8.1.1 + user Fiji copy with MorphoLibJ and 3D ImageJ Suite
  src/pilotbench/             io, manifest, crops, linking, metrics, runner, synthetic
  scripts/01_manifest.py      step 1  showinf OME-XML -> tiles_manifest.csv + overlap check
  scripts/02_extract_crops.py step 2  bfconvert -series -crop -> crops/<id>/image.ome.tiff + intensity stats
  scripts/03a_run_fiji.py     step 3a Fiji baseline (runs 03a_fiji_segment.ijm headless)
  scripts/03b_vfm_segment.py  step 3b Cellpose-SAM zero-shot 3D on one GPU
  scripts/04_evaluate.py      step 4  F1, linked JTPR, runtime projection, decision
  slurm/*.sbatch              one job per step, each with a smoke mode
  tests/test_core.py          unit tests (run by the step 4 smoke job)
```

Installed outside git, under `/project/rcc/mehta5/Confocal/`: `.confocal/` (env), `.cache/` (conda, pip, torch, Cellpose weights, Java prefs), and `tools/` (bftools, Fiji). Outputs go to `/scratch/midway3/mehta5/confocal_pilot/`.

## One-time setup (login node: needs internet)

```bash
cd /project/rcc/mehta5/Confocal            # or this worktree
bash benchmark/env/create_env.sh           # mamba env .confocal (~10 min on GPFS)
bash benchmark/env/setup_tools.sh          # bftools 8.1.1 (GitHub release) + Fiji plugins
mkdir -p /scratch/midway3/mehta5/confocal_pilot/logs
```

Verify:

```bash
source benchmark/env/_hpc_env.sh && python -c "import cellpose, torch; print(cellpose.version, torch.__version__)"
showinf -version | tail -1                 # Bio-Formats 8.1.1, same as Fiji
ls tools/Fiji/plugins | grep -E 'MorphoLibJ|mcib3d'
ls ~/.cellpose ~/.imagej 2>&1 | head -2    # should not exist: caches live in /project
```

## Smoke tests (all passed on 2026-12-21; results in plan §10)

Run each from the repository root, because the jobs use `$SLURM_SUBMIT_DIR`.

| Step | Command | Success looks like |
|---|---|---|
| 1 | `sbatch --export=ALL,SMOKE=1 benchmark/slurm/01_manifest.sbatch` | the log shows 1024 x 1024 x 28, 4 channels, uint16, dx 0.3107, dz 0.45, a `stage_source`, and `significant_bits` |
| 1 (full) | `sbatch benchmark/slurm/01_manifest.sbatch` | reads metadata only for all 98 G003 tiles (~5 min); prints the overlap check for the nominal grid and for the researcher's measured step (the `.oir` files hold no X/Y stage position; plan §4.1) |
| 2 | `sbatch --export=ALL,CROPS=smoke_G003_0050 benchmark/slurm/02_crops.sbatch` | `crops/smoke_G003_0050/image.ome.tiff` with shape ZCYX 28 x 4 x 512 x 512, uint16, voxel sizes kept; a row in `intensity_stats.csv`; raw folder unchanged |
| 3a | `sbatch --export=ALL,CROP=smoke_G003_0050 benchmark/slurm/03a_fiji.sbatch` | `results/fiji/smoke_G003_0050/{soma_mask.tif,nuc_mask.tif,links.csv,runtime.json}` |
| 3b | `sbatch --export=ALL,CHECK_ONLY=1 benchmark/slurm/03b_cpsam.sbatch` | `CHECK_OK`; the log names the RTX 6000 and shows sm_75 in the arch list |
| 3b | `sbatch --export=ALL,CROP=smoke_G003_0050 benchmark/slurm/03b_cpsam.sbatch` | the same four files under `results/cpsam_v2/smoke_G003_0050/` (directory = `cellpose.model`; add `,VARIANT=<name>` for a zero-shot variant from `cellpose.variants`, written to `results/cpsam_v2-<name>/`) |
| 4 | `sbatch --export=ALL,SYNTHETIC=1 benchmark/slurm/04_eval.sbatch` | pytest passes; `SYNTHETIC ... PASS` (soma F1 0.8889, nucleus F1 1.0, JTPR 0.4) |

Steps 1 and 2 must finish before 3a and 3b. To chain them: `sbatch --dependency=afterok:<jobid> ...`.

Check results:

```bash
O=/scratch/midway3/mehta5/confocal_pilot
tail -40 $O/logs/cp_01_manifest_*.out
column -s, -t < $O/crops/intensity_stats.csv | less -S     # max / highest_bit: is the data really 12-bit?
cat $O/results/*/smoke_G003_0050/runtime.json
sacct -j <jobid> --format=JobID,Partition,NodeList,Elapsed,MaxRSS,State
```

The masks from smoke runs use default parameters and may be poor. Smoke runs show that the code executes. They say nothing about accuracy or speed.

## Deferred until there is ground truth (plan §4, §7)

1. Pick the 6–8 crops by eye: Standard vs. Hard buckets, tune vs. test split, with tuning and test crops on different tiles. Add them to `crops:` in `pilot.yaml` before any segmentation is seen.
2. Annotate the test crops in 3D: every PC soma, its nucleus, and the link table. Store each as `annotations/gt/<crop_id>/{soma_mask.tif,nuc_mask.tif,links.csv}` under `/project`, never only on scratch.
3. Tune Fiji on the tuning crops only, then freeze `fiji:` in `pilot.yaml`. Run Cellpose zero-shot. Use the 2D + stitch fallback only if 3D fails on the Hard bucket.
4. Add a `fulltile` crop entry (`x0: 0, y0: 0, w: 1024, h: 1024, split: timing`) and run both methods on it for the runtime projection.
5. Run `sbatch benchmark/slurm/04_eval.sbatch`. It refuses to score until every test crop has ground truth.

## Conventions

- Raw data are read-only. Step 2 fails if anything in the raw folder changes.
- Data stay uint16 end to end, never rescaled to 8-bit.
- Crops are saved with all 4 channels, because `bfconvert -channel` takes only one index. Channel indices are selected from `channels:` in the config: 0 is DAPI, 1 is the PC marker.
- Fiji never opens the OME-TIFF itself: in headless mode the Bio-Formats Importer returns no image. `03a_run_fiji.py` reads the crop with the same Python reader Cellpose uses and hands Fiji one calibrated uint16 stack per channel. The macro ends with `System.exit(0)` because `run("Quit")` left the JVM hanging.
- Only X/Y border-touching objects are removed. Z-touching objects are kept and flagged `touches_z`, because the stack is thinner than a soma.
- Docstrings follow the Google style and the comment guide in `L2LGWAS_DFE/.claude/comments.md`: they cite plan sections rather than restating them.
