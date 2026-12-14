"""Real FFmpeg lavfi integration tests for shortform_audio_kit."""

from __future__ import annotations

import io
import json
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout

from shortform_audio_kit import (
    SfxEvent,
    build_sfx_bus,
    find_sfx,
    index_sfx_directory,
    mix_three_layer,
    probe_duration_s,
    probe_loudness,
    trim_silence,
)
from shortform_audio_kit.cli import main as cli_main


def _make_tone_with_silence(path: str, *, lead_s: float = 0.6, tone_s: float = 0.8, tail_s: float = 0.6) -> None:
    filter_expr = (
        f"[0:a]atrim=0:{lead_s}[s1];"
        f"[1:a]atrim=0:{tone_s}[t];"
        f"[2:a]atrim=0:{tail_s}[s2];"
        "[s1][t][s2]concat=n=3:v=0:a=1[out]"
    )
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=48000:cl=stereo",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=48000",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=48000:cl=stereo",
            "-filter_complex",
            filter_expr,
            "-map",
            "[out]",
            path,
        ],
        check=True,
        capture_output=True,
    )


def _make_sine(path: str, *, freq: int, duration_s: float, volume: float = 0.5) -> None:
    # FFmpeg's lavfi sine generator defaults to 0.125 amplitude; scale so volume=0.5 is ~ -6 dBFS.
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-t",
            f"{duration_s:.3f}",
            "-i",
            f"sine=frequency={freq}:sample_rate=48000",
            "-af",
            f"aformat=sample_rates=48000:channel_layouts=stereo,volume={volume * 8.0}",
            path,
        ],
        check=True,
        capture_output=True,
    )


class ShortformAudioKitTests(unittest.TestCase):
    def test_trim_silence_removes_leading_and_trailing_pauses(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raw_path = os.path.join(tmp, "raw.wav")
            clean_path = os.path.join(tmp, "clean.wav")
            _make_tone_with_silence(raw_path, lead_s=0.7, tone_s=0.8, tail_s=0.7)
            raw_dur = probe_duration_s(raw_path)
            trim_silence(raw_path, clean_path)
            clean_dur = probe_duration_s(clean_path)
            loudness = probe_loudness(clean_path)
            self.assertGreater(raw_dur, 2.0)
            self.assertLess(clean_dur, 1.2)
            self.assertGreater(clean_dur, 0.5)
            self.assertGreater(loudness["mean_volume"], -25.0)

    def test_build_sfx_bus_with_events_and_empty_events(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sfx_a = os.path.join(tmp, "whoosh.wav")
            bus_with = os.path.join(tmp, "bus_with.wav")
            bus_empty = os.path.join(tmp, "bus_empty.wav")
            _make_sine(sfx_a, freq=880, duration_s=0.3, volume=0.7)

            build_sfx_bus([SfxEvent(path=sfx_a, at_ms=250, gain_db=-2.0)], duration_s=2.0, output_path=bus_with)
            build_sfx_bus([], duration_s=2.0, output_path=bus_empty)

            self.assertAlmostEqual(probe_duration_s(bus_with), 2.0, delta=0.05)
            self.assertAlmostEqual(probe_duration_s(bus_empty), 2.0, delta=0.05)
            self.assertGreater(probe_loudness(bus_with)["max_volume"], -15.0)
            self.assertLess(probe_loudness(bus_empty)["max_volume"], -90.0)

    def test_mix_three_layer_full_and_minimal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bgm = os.path.join(tmp, "bgm.wav")
            vo = os.path.join(tmp, "vo.wav")
            sfx = os.path.join(tmp, "sfx.wav")
            out_full = os.path.join(tmp, "master_full.wav")
            out_vo_only = os.path.join(tmp, "master_vo.wav")

            _make_sine(bgm, freq=220, duration_s=2.5, volume=0.6)
            _make_sine(vo, freq=440, duration_s=1.8, volume=0.5)
            _make_sine(sfx, freq=1200, duration_s=0.2, volume=0.6)
            bus = os.path.join(tmp, "bus.wav")
            build_sfx_bus([SfxEvent(path=sfx, at_ms=500)], duration_s=2.5, output_path=bus)

            res_full = mix_three_layer(bgm, vo, bus, out_full, duration_s=2.5)
            self.assertAlmostEqual(probe_duration_s(out_full), 2.5, delta=0.05)
            self.assertLessEqual(res_full["loudness"]["max_volume"], 0.0)
            self.assertGreater(res_full["loudness"]["mean_volume"], -25.0)

            res_vo = mix_three_layer(None, vo, None, out_vo_only, duration_s=2.5)
            self.assertAlmostEqual(probe_duration_s(out_vo_only), 2.5, delta=0.05)
            self.assertGreater(res_vo["loudness"]["mean_volume"], -25.0)

    def test_sfx_index_and_cli_probe(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sub = os.path.join(tmp, "whooshes")
            os.makedirs(sub)
            w1 = os.path.join(sub, "fast_whoosh_01.wav")
            hidden = os.path.join(sub, ".hidden.wav")
            txt = os.path.join(sub, "notes.txt")
            _make_sine(w1, freq=600, duration_s=0.25)
            _make_sine(hidden, freq=600, duration_s=0.25)
            with open(txt, "w", encoding="utf-8") as fh:
                fh.write("ignore")

            entries = index_sfx_directory(tmp, include_duration=True)
            self.assertEqual(len(entries), 1)
            self.assertAlmostEqual(entries[0]["duration_s"], 0.25, delta=0.05)
            self.assertEqual(len(find_sfx(entries, "whoosh 01")), 1)
            self.assertEqual(len(find_sfx(entries, "explosion")), 0)

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli_main(["probe", w1])
            self.assertEqual(rc, 0)
            parsed = json.loads(buf.getvalue())
            self.assertIn("duration_s", parsed)
            self.assertIn("loudness", parsed)

    def test_validation_and_cli_trim_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sfx = os.path.join(tmp, "hit.wav")
            _make_sine(sfx, freq=500, duration_s=0.2)
            with self.assertRaises(ValueError):
                build_sfx_bus([SfxEvent(path=sfx, at_ms=-10)], duration_s=1.0, output_path=os.path.join(tmp, "bad.wav"))

            raw = os.path.join(tmp, "raw_cli.wav")
            trimmed = os.path.join(tmp, "trimmed_cli.wav")
            _make_tone_with_silence(raw, lead_s=0.5, tone_s=0.6, tail_s=0.5)
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli_main(["trim", raw, trimmed])
            self.assertEqual(rc, 0)
            self.assertTrue(os.path.isfile(trimmed))
            self.assertLess(probe_duration_s(trimmed), 1.0)


if __name__ == "__main__":
    unittest.main()
