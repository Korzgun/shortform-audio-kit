"""Command-line interface for shortform-audio-kit."""

from __future__ import annotations

import argparse
import json
import sys

from .mixer import mix_three_layer, probe_duration_s, probe_loudness, trim_silence
from .sfx_index import find_sfx, index_sfx_directory


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="shortform-audio-kit")
    sub = parser.add_subparsers(dest="command", required=True)

    p_trim = sub.add_parser("trim", help="Trim leading/trailing silence from voiceover audio")
    p_trim.add_argument("input_path")
    p_trim.add_argument("output_path")
    p_trim.add_argument("--threshold-db", type=float, default=-42.0)

    p_probe = sub.add_parser("probe", help="Print JSON duration and volumedetect loudness")
    p_probe.add_argument("media_path")

    p_idx = sub.add_parser("index-sfx", help="Index and search an SFX directory")
    p_idx.add_argument("root_dir")
    p_idx.add_argument("--query", default="")
    p_idx.add_argument("--limit", type=int, default=10)
    p_idx.add_argument("--durations", action="store_true")

    p_mix = sub.add_parser("mix", help="Run 3-layer sidechain broadcast mix")
    p_mix.add_argument("--vo", required=True)
    p_mix.add_argument("--bgm", default=None)
    p_mix.add_argument("--sfx-bus", default=None)
    p_mix.add_argument("--duration", type=float, required=True)
    p_mix.add_argument("--out", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "trim":
        out = trim_silence(args.input_path, args.output_path, threshold_db=args.threshold_db)
        print(json.dumps({"output_path": out}))
        return 0
    if args.command == "probe":
        payload = {
            "duration_s": round(probe_duration_s(args.media_path), 3),
            "loudness": probe_loudness(args.media_path),
        }
        print(json.dumps(payload, indent=2))
        return 0
    if args.command == "index-sfx":
        entries = index_sfx_directory(args.root_dir, include_duration=args.durations)
        matches = find_sfx(entries, args.query, limit=args.limit) if args.query else entries[: args.limit]
        print(json.dumps({"total": len(entries), "matches": matches}, indent=2))
        return 0
    if args.command == "mix":
        result = mix_three_layer(
            args.bgm,
            args.vo,
            args.sfx_bus,
            args.out,
            duration_s=args.duration,
        )
        print(json.dumps(result, indent=2))
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
