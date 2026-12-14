# shortform-audio-kit

**[English](README.md) · [Türkçe](README.tr.md)**

Zero-dependency Python + FFmpeg audio toolkit for vertical short-form video pipelines.

## Features

- **Symmetric silence trimming (`trim_silence`)**: Trims leading and trailing pauses with `silenceremove` + `areverse`, applies 85 Hz high-pass filtering and light speech compression, and normalizes to 48 kHz stereo.
- **Sample-accurate SFX bus (`build_sfx_bus`)**: Places sound-effect clips at exact millisecond offsets (`adelay`) with per-event gain (`volume`) and length caps.
- **3-layer broadcast mix (`mix_three_layer`)**: Combines voiceover, sidechain-ducked background music (`sidechaincompress`), and SFX bus through a brickwall peak limiter (`alimiter`).
- **SFX directory indexer (`index_sfx_directory`, `find_sfx`)**: Recursively catalogs local CC0/royalty-free audio folders by filename tokens, tags, and optional FFprobe durations.

## Requirements

- Python 3.10+
- `ffmpeg` and `ffprobe` available on `PATH` (or passed explicitly via `ffmpeg_bin` / `ffprobe_bin`).

## Quick Start

```python
from shortform_audio_kit import SfxEvent, build_sfx_bus, mix_three_layer, trim_silence

clean_vo = trim_silence("raw_vo.wav", "vo_clean.wav")
sfx_bus = build_sfx_bus(
    [SfxEvent(path="whoosh.wav", at_ms=400, gain_db=-4.0)],
    duration_s=15.0,
    output_path="sfx_bus.wav",
)
result = mix_three_layer(
    bgm_path="bgm.mp3",
    vo_path=clean_vo,
    sfx_bus_path=sfx_bus,
    output_path="master.wav",
    duration_s=15.0,
)
print(result["loudness"])
```

## CLI

```bash
shortform-audio-kit trim raw_vo.wav vo_clean.wav
shortform-audio-kit probe master.wav
shortform-audio-kit index-sfx ./sfx_library --query whoosh
shortform-audio-kit mix --vo vo_clean.wav --bgm bgm.mp3 --duration 15.0 --out master.wav
```

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```
