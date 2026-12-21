"""Config, image I/O and resource logging shared by every pilot step.

Reads `config/pilot.yaml`, reads the crop OME-TIFFs written by bfconvert into a fixed
(Z, C, Y, X) order, writes uint16 label masks, and measures the wall-clock / peak-RAM /
peak-VRAM numbers that docs/pilot_benchmark_plan.md §4.3 requires in `runtime.json`.
"""

from __future__ import annotations

import json
import os
import platform
import resource
import socket
import threading
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import tifffile
import yaml

# Bio-Formats writes physical sizes with explicit units; convert all of them to µm.
_UNIT_TO_UM = {"µm": 1.0, "um": 1.0, "micron": 1.0, "nm": 1e-3, "mm": 1e3, "m": 1e6, "pm": 1e-6}


def unit_to_um(value: float | None, unit: str | None) -> float | None:
    """Convert an OME length to µm; an absent unit means µm (the OME schema default).

    Returns None for a missing value or a unit that is not a physical length (e.g. OME's
    "reference frame"), so callers fall back instead of silently mixing units.
    """
    if value is None:
        return None
    if unit is None or unit == "":
        return float(value)
    factor = _UNIT_TO_UM.get(unit)
    return None if factor is None else float(value) * factor


def load_config(path: str | os.PathLike) -> dict[str, Any]:
    """Load `pilot.yaml` and expand `${ENV}` references in its string values.

    Expansion lets the same config resolve `$CONFOCAL_ROOT` on any node while keeping the
    absolute scratch paths in one file (plan §6.1).
    """
    with open(path) as fh:
        cfg = yaml.safe_load(fh)

    def _expand(obj: Any) -> Any:
        if isinstance(obj, str):
            return os.path.expandvars(obj)
        if isinstance(obj, dict):
            return {k: _expand(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [_expand(v) for v in obj]
        return obj

    return _expand(cfg)


@dataclass
class Volume:
    """A crop held in memory in a fixed axis order.

    Attributes:
        data: uint16 array shaped (Z, C, Y, X). Kept uint16 end to end: the plan forbids
            rescaling to 8-bit (§3, "12-bit data" row).
        dx_um, dy_um, dz_um: voxel size read from the OME-XML of the file itself, not from
            config, so a bfconvert that drops calibration is caught by the smoke test.
        channel_names: names from the OME-XML, in the order of axis C.
    """

    data: np.ndarray
    dx_um: float | None
    dy_um: float | None
    dz_um: float | None
    channel_names: list[str] = field(default_factory=list)


def read_ome_tiff(path: str | os.PathLike) -> Volume:
    """Read an OME-TIFF and return it as (Z, C, Y, X) with its voxel size.

    bfconvert's axis order depends on the source dimension order, so the series axes are
    read from the file and permuted rather than assumed. Missing Z or C axes are inserted
    as length-1 so downstream code has one shape convention.
    """
    with tifffile.TiffFile(path) as tf:
        series = tf.series[0]
        arr = series.asarray()
        axes = series.axes.upper().replace("S", "C")
        ome = tf.ome_metadata
    # Drop a singleton time axis; the pilot never has more than one time point.
    if "T" in axes:
        idx = axes.index("T")
        if arr.shape[idx] != 1:
            raise ValueError(f"{path}: T={arr.shape[idx]} not supported")
        arr = np.take(arr, 0, axis=idx)
        axes = axes.replace("T", "")
    for ax in "ZC":
        if ax not in axes:
            arr = arr[np.newaxis]
            axes = ax + axes
    arr = np.transpose(arr, [axes.index(a) for a in "ZCYX"])

    dx = dy = dz = None
    names: list[str] = []
    if ome:
        root = ET.fromstring(ome)
        px = root.find(".//{*}Pixels")
        if px is not None:
            dx = unit_to_um(_f(px.get("PhysicalSizeX")), px.get("PhysicalSizeXUnit"))
            dy = unit_to_um(_f(px.get("PhysicalSizeY")), px.get("PhysicalSizeYUnit"))
            dz = unit_to_um(_f(px.get("PhysicalSizeZ")), px.get("PhysicalSizeZUnit"))
            names = [c.get("Name") or c.get("ID") or "" for c in px.findall("{*}Channel")]
    return Volume(np.ascontiguousarray(arr), dx, dy, dz, names)


def _f(text: str | None) -> float | None:
    """Parse an optional XML attribute as float."""
    return None if text in (None, "") else float(text)


def write_labels(path: str | os.PathLike, labels: np.ndarray, voxel_um: tuple[float, float, float]) -> None:
    """Write a 3D label image as uint16 (Z, Y, X) ImageJ TIFF with calibration.

    uint16 caps a crop at 65,535 objects, far above the few hundred nuclei a 512 x 512
    crop can hold; the check makes an overflow loud instead of wrapping label ids.

    Args:
        voxel_um: (dz, dy, dx) in µm, written as ImageJ calibration so Fiji and napari open
            the mask at the same physical scale as the crop.
    """
    if labels.max(initial=0) > np.iinfo(np.uint16).max:
        raise OverflowError(f"{path}: {labels.max()} labels exceed uint16")
    write_stack(path, labels.astype(np.uint16, copy=False), voxel_um)


def write_stack(path: str | os.PathLike, stack: np.ndarray, voxel_um: tuple[float, float, float]) -> None:
    """Write a uint16 (Z, Y, X) stack as a calibrated ImageJ TIFF.

    Also used to hand Fiji one channel of a crop: headless Fiji cannot get an image back
    from the Bio-Formats Importer, but opens a plain ImageJ TIFF with `open()`.

    Args:
        voxel_um: (dz, dy, dx) in µm, stored as ImageJ calibration.
    """
    if stack.dtype != np.uint16:
        raise TypeError(f"{path}: expected uint16, got {stack.dtype}")
    dz, dy, dx = voxel_um
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    tifffile.imwrite(
        path,
        stack,
        imagej=True,
        resolution=(1.0 / dx, 1.0 / dy),
        metadata={"axes": "ZYX", "spacing": dz, "unit": "um"},
    )


def read_labels(path: str | os.PathLike) -> np.ndarray:
    """Read a label TIFF as a (Z, Y, X) integer array.

    MorphoLibJ's Label Size Filtering writes 32-bit float labels; they are cast to int64
    after checking every value is integral, so a real intensity image passed by mistake
    fails here instead of being binned into nonsense labels.
    """
    arr = tifffile.imread(path)
    if np.issubdtype(arr.dtype, np.floating):
        if not np.all(np.mod(arr, 1) == 0) or arr.min() < 0:
            raise ValueError(f"{path}: float image is not a label image")
        arr = arr.astype(np.int64)
    return arr[np.newaxis] if arr.ndim == 2 else arr


class ResourceMonitor:
    """Context manager recording wall-clock time, peak host RAM and peak GPU memory.

    Wall-clock includes everything inside the `with` block, so callers put reading the
    crop and writing the masks inside it (plan §4.3: "wall-clock time including I/O").

    CPU use is (user + sys) of this process and its waited-for children over the block.
    Host RAM is the max of a 0.2 s RSS sampler over this process and its children (Fiji
    runs as a child JVM) and `getrusage` maxrss, which catches peaks shorter than a sample.
    GPU memory is `torch.cuda.max_memory_allocated` (what PyTorch allocated) plus a sampled
    NVML device total, which also counts the CUDA context and cuDNN workspaces and is the
    number to compare against the 24 GB card.
    """

    def __init__(self, gpu_index: int | None = None, interval_s: float = 0.2):
        self.gpu_index = gpu_index
        self.interval_s = interval_s
        self.result: dict[str, Any] = {}
        self._stop = threading.Event()
        self._peak_rss = 0
        self._peak_nvml = 0

    def _sample(self) -> None:
        import psutil

        proc = psutil.Process()
        handle = None
        if self.gpu_index is not None:
            try:
                import pynvml

                pynvml.nvmlInit()
                handle = pynvml.nvmlDeviceGetHandleByIndex(self.gpu_index)
            except Exception:  # NVML missing must not abort a benchmark run.
                handle = None
        while not self._stop.is_set():
            try:
                rss = proc.memory_info().rss + sum(
                    c.memory_info().rss for c in proc.children(recursive=True)
                )
                self._peak_rss = max(self._peak_rss, rss)
                if handle is not None:
                    import pynvml

                    self._peak_nvml = max(self._peak_nvml, pynvml.nvmlDeviceGetMemoryInfo(handle).used)
            except Exception:
                pass
            self._stop.wait(self.interval_s)

    def __enter__(self) -> "ResourceMonitor":
        if self.gpu_index is not None:
            import torch

            torch.cuda.reset_peak_memory_stats()
        self._cpu0 = _cpu_seconds()
        self._thread = threading.Thread(target=self._sample, daemon=True)
        self._thread.start()
        self._t0 = time.perf_counter()
        return self

    def __exit__(self, *exc: Any) -> None:
        wall = time.perf_counter() - self._t0
        self._stop.set()
        self._thread.join()
        # ru_maxrss is KiB on Linux.
        rusage_peak = max(
            resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
        ) * 1024
        cpu = _cpu_seconds() - self._cpu0
        self.result = {
            "wall_clock_s": round(wall, 3),
            "cpu_s": round(cpu, 3),
            # CPUs actually kept busy; the runtime projection packs jobs by this, not by
            # the Slurm allocation (metrics.project_node_hours).
            "cpus_used": round(cpu / wall, 3) if wall > 0 else None,
            "peak_host_rss_gb": round(max(self._peak_rss, rusage_peak) / 1e9, 3),
        }
        if self.gpu_index is not None:
            import torch

            self.result["peak_vram_torch_gb"] = round(torch.cuda.max_memory_allocated() / 1e9, 3)
            self.result["peak_vram_nvml_gb"] = round(self._peak_nvml / 1e9, 3) if self._peak_nvml else None


def _cpu_seconds() -> float:
    """User + system CPU seconds of this process plus its waited-for children (e.g. the Fiji JVM)."""
    total = 0.0
    for who in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN):
        r = resource.getrusage(who)
        total += r.ru_utime + r.ru_stime
    return total


def host_info() -> dict[str, Any]:
    """Describe the node a run used, for `runtime.json` and the runtime projection."""
    return {
        "hostname": socket.gethostname(),
        "slurm_job_id": os.environ.get("SLURM_JOB_ID"),
        "slurm_partition": os.environ.get("SLURM_JOB_PARTITION"),
        "cpus_allocated": int(os.environ.get("SLURM_CPUS_PER_TASK", os.cpu_count() or 1)),
        "python": platform.python_version(),
    }


def write_json(path: str | os.PathLike, obj: dict[str, Any]) -> None:
    """Write a JSON file, creating parent folders; numpy scalars are converted."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as fh:
        json.dump(obj, fh, indent=2, default=lambda o: o.item() if hasattr(o, "item") else str(o))
