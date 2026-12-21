"""Pilot benchmark of headless Fiji vs. Cellpose-SAM for 3D Purkinje soma and nucleus segmentation.

Shared library for the four steps in docs/pilot_benchmark_plan.md §4: tile manifest and
overlap check (`manifest`), pilot crops (`crops`), the post-processing both methods share
(`linking`), and scoring plus runtime projection (`metrics`). `io` holds config, image and
resource-logging helpers used by every step.
"""

__version__ = "0.1.0"
