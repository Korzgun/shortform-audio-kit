"""Zero-dependency FFmpeg 3-layer broadcast audio toolkit for short-form video."""

from .mixer import (
    SfxEvent,
    build_sfx_bus,
    mix_three_layer,
    probe_duration_s,
    probe_loudness,
    resolve_binary,
    trim_silence,
)
from .sfx_index import find_sfx, index_sfx_directory

__all__ = [
    "SfxEvent",
    "build_sfx_bus",
    "find_sfx",
    "index_sfx_directory",
    "mix_three_layer",
    "probe_duration_s",
    "probe_loudness",
    "resolve_binary",
    "trim_silence",
]
