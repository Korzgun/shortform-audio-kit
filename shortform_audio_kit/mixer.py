"""FFmpeg-based silence trimming, sample-accurate SFX busing, and 3-layer sidechain mixing."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass


@dataclass(frozen=True)
class SfxEvent:
    """Single sound-effect placement on the timeline."""

    path: str
    at_ms: int
    gain_db: float = -3.0
    duration_s: float | None = None


def resolve_binary(name: str, override: str | None = None) -> str:
    """Resolve an executable path via explicit override or PATH lookup."""
    candidate = override or shutil.which(name)
    if not candidate:
        raise FileNotFoundError(f"Required executable '{name}' not found on PATH.")
    return candidate


def _run_checked(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed ({proc.returncode}): {' '.join(cmd)}\n{proc.stderr.strip()}")
    return proc


def probe_duration_s(media_path: str, *, ffprobe_bin: str | None = None) -> float:
    """Return media duration in seconds using ffprobe."""
    ffprobe = resolve_binary("ffprobe", ffprobe_bin)
    proc = _run_checked(
        [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            media_path,
        ]
    )
    return float(proc.stdout.strip())


def probe_loudness(media_path: str, *, ffmpeg_bin: str | None = None) -> dict[str, float]:
    """Measure mean and max volume (dB) via FFmpeg volumedetect."""
    ffmpeg = resolve_binary("ffmpeg", ffmpeg_bin)
    proc = _run_checked([ffmpeg, "-i", media_path, "-af", "volumedetect", "-f", "null", "-"])
    mean_match = re.search(r"mean_volume:\s*([-\d.]+)\s*dB", proc.stderr)
    max_match = re.search(r"max_volume:\s*([-\d.]+)\s*dB", proc.stderr)
    return {
        "mean_volume": float(mean_match.group(1)) if mean_match else -99.0,
        "max_volume": float(max_match.group(1)) if max_match else -99.0,
    }


def trim_silence(
    input_path: str,
    output_path: str,
    *,
    threshold_db: float = -42.0,
    highpass_hz: int = 85,
    sample_rate: int = 48000,
    ffmpeg_bin: str | None = None,
) -> str:
    """Trim leading and trailing silence symmetrically and normalize speech to 48 kHz stereo."""
    ffmpeg = resolve_binary("ffmpeg", ffmpeg_bin)
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    af_chain = (
        f"silenceremove=start_periods=1:start_threshold={threshold_db}dB,"
        f"areverse,silenceremove=start_periods=1:start_threshold={threshold_db}dB,areverse,"
        f"highpass=f={highpass_hz},"
        "acompressor=threshold=-18dB:ratio=3:attack=10:release=120,"
        f"aformat=sample_rates={sample_rate}:channel_layouts=stereo"
    )
    _run_checked([ffmpeg, "-y", "-i", input_path, "-af", af_chain, output_path])
    return output_path


def build_sfx_bus(
    events: list[SfxEvent],
    duration_s: float,
    output_path: str,
    *,
    sample_rate: int = 48000,
    ffmpeg_bin: str | None = None,
) -> str:
    """Render timestamped SFX clips onto a unified stereo WAV bus matching duration_s."""
    if duration_s <= 0:
        raise ValueError("duration_s must be positive.")
    ffmpeg = resolve_binary("ffmpeg", ffmpeg_bin)
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)

    if not events:
        _run_checked(
            [
                ffmpeg,
                "-y",
                "-f",
                "lavfi",
                "-t",
                f"{duration_s:.3f}",
                "-i",
                f"anullsrc=r={sample_rate}:cl=stereo",
                output_path,
            ]
        )
        return output_path

    cmd = [ffmpeg, "-y", "-f", "lavfi", "-t", f"{duration_s:.3f}", "-i", f"anullsrc=r={sample_rate}:cl=stereo"]
    filters = [f"[0:a]aformat=sample_rates={sample_rate}:channel_layouts=stereo[base]"]
    mix_labels = ["[base]"]

    for idx, ev in enumerate(events, start=1):
        if ev.at_ms < 0:
            raise ValueError(f"SFX offset must be >= 0 ms, got {ev.at_ms}")
        cmd.extend(["-i", ev.path])
        steps = [f"aformat=sample_rates={sample_rate}:channel_layouts=stereo"]
        if ev.duration_s is not None:
            steps.append(f"atrim=0:{ev.duration_s:.3f},asetpts=PTS-STARTPTS")
        steps.append(f"volume={ev.gain_db:.2f}dB")
        steps.append(f"adelay={ev.at_ms}|{ev.at_ms}")
        steps.append(f"apad=whole_dur={duration_s:.3f}")
        label = f"[sfx_{idx}]"
        filters.append(f"[{idx}:a]{','.join(steps)}{label}")
        mix_labels.append(label)

    filters.append(
        f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:normalize=0,"
        f"atrim=0:{duration_s:.3f},asetpts=PTS-STARTPTS[out]"
    )
    cmd.extend(["-filter_complex", ";".join(filters), "-map", "[out]", output_path])
    _run_checked(cmd)
    return output_path


def mix_three_layer(
    bgm_path: str | None,
    vo_path: str,
    sfx_bus_path: str | None,
    output_path: str,
    *,
    duration_s: float,
    vo_delay_ms: int = 120,
    bgm_gain: float = 0.22,
    vo_gain: float = 1.6,
    sfx_gain: float = 0.9,
    fade_in_s: float = 0.2,
    fade_out_s: float = 0.5,
    sidechain_threshold: float = 0.035,
    sidechain_ratio: float = 4.5,
    sample_rate: int = 48000,
    ffmpeg_bin: str | None = None,
) -> dict[str, object]:
    """Mix BGM (sidechain-ducked by VO), voiceover, and SFX bus with peak limiting."""
    if duration_s <= 0:
        raise ValueError("duration_s must be positive.")
    ffmpeg = resolve_binary("ffmpeg", ffmpeg_bin)
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)

    null_src = f"anullsrc=r={sample_rate}:cl=stereo"
    cmd = [ffmpeg, "-y"]

    if bgm_path:
        cmd.extend(["-stream_loop", "-1", "-i", bgm_path])
    else:
        cmd.extend(["-f", "lavfi", "-t", f"{duration_s:.3f}", "-i", null_src])

    cmd.extend(["-i", vo_path])

    if sfx_bus_path:
        cmd.extend(["-i", sfx_bus_path])
    else:
        cmd.extend(["-f", "lavfi", "-t", f"{duration_s:.3f}", "-i", null_src])

    fade_out_start = max(0.0, duration_s - fade_out_s)
    effective_bgm_gain = bgm_gain if bgm_path else 0.0
    effective_sfx_gain = sfx_gain if sfx_bus_path else 0.0

    filter_complex = ";".join(
        [
            (
                f"[0:a]aformat=sample_rates={sample_rate}:channel_layouts=stereo,"
                f"volume={effective_bgm_gain:.4f},"
                f"afade=t=in:st=0:d={fade_in_s:.3f},"
                f"afade=t=out:st={fade_out_start:.3f}:d={fade_out_s:.3f},"
                f"apad=whole_dur={duration_s:.3f}[bgm_pre]"
            ),
            (
                f"[1:a]aformat=sample_rates={sample_rate}:channel_layouts=stereo,"
                f"adelay={vo_delay_ms}|{vo_delay_ms},"
                f"volume={vo_gain:.4f},"
                f"apad=whole_dur={duration_s:.3f},asplit=2[vo_sc][vo_mix]"
            ),
            (
                f"[bgm_pre][vo_sc]sidechaincompress=threshold={sidechain_threshold}:"
                f"ratio={sidechain_ratio}:attack=15:release=240[bgm_ducked]"
            ),
            (
                f"[2:a]aformat=sample_rates={sample_rate}:channel_layouts=stereo,"
                f"volume={effective_sfx_gain:.4f},"
                f"apad=whole_dur={duration_s:.3f}[sfx_mix]"
            ),
            (
                "[bgm_ducked][vo_mix][sfx_mix]amix=inputs=3:duration=first:normalize=0,"
                f"alimiter=limit=0.95:attack=3:release=50,atrim=0:{duration_s:.3f},asetpts=PTS-STARTPTS[out]"
            ),
        ]
    )

    cmd.extend(["-filter_complex", filter_complex, "-map", "[out]", "-ar", str(sample_rate), "-ac", "2", output_path])
    _run_checked(cmd)
    loudness = probe_loudness(output_path, ffmpeg_bin=ffmpeg)
    return {"output_path": output_path, "duration_s": duration_s, "loudness": loudness}
