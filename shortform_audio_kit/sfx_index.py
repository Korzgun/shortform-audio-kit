"""Recursive sound-effect asset indexer and token search."""

from __future__ import annotations

import os
import re

from .mixer import probe_duration_s

DEFAULT_EXTENSIONS = (".wav", ".mp3", ".m4a", ".ogg", ".flac")


def _tokenize(text: str) -> list[str]:
    return [tok for tok in re.split(r"[^a-z0-9]+", text.lower()) if tok]


def index_sfx_directory(
    root_dir: str,
    *,
    extensions: tuple[str, ...] = DEFAULT_EXTENSIONS,
    include_duration: bool = False,
    ffprobe_bin: str | None = None,
) -> list[dict[str, object]]:
    """Index audio files under root_dir with normalized search tokens."""
    if not os.path.isdir(root_dir):
        raise FileNotFoundError(f"SFX directory not found: {root_dir}")

    ext_set = {e.lower() for e in extensions}
    items: list[dict[str, object]] = []
    for dirpath, _, filenames in os.walk(root_dir):
        for name in sorted(filenames):
            if name.startswith("."):
                continue
            ext = os.path.splitext(name)[1].lower()
            if ext not in ext_set:
                continue
            full_path = os.path.join(dirpath, name)
            rel_path = os.path.relpath(full_path, root_dir)
            entry: dict[str, object] = {
                "name": name,
                "rel_path": rel_path,
                "path": full_path,
                "tokens": _tokenize(rel_path),
                "size_bytes": os.path.getsize(full_path),
            }
            if include_duration:
                entry["duration_s"] = round(probe_duration_s(full_path, ffprobe_bin=ffprobe_bin), 3)
            items.append(entry)
    return items


def find_sfx(index: list[dict[str, object]], query: str, *, limit: int = 10) -> list[dict[str, object]]:
    """Return indexed SFX entries matching all whitespace/punctuation tokens in query."""
    q_tokens = _tokenize(query)
    if not q_tokens:
        return index[:limit]

    scored: list[tuple[int, dict[str, object]]] = []
    for item in index:
        rel_lower = str(item.get("rel_path", "")).lower()
        tokens = set(item.get("tokens", []))
        hits = sum(1 for qt in q_tokens if qt in tokens or qt in rel_lower)
        if hits == len(q_tokens):
            exact_hits = sum(1 for qt in q_tokens if qt in tokens)
            scored.append((exact_hits, item))

    scored.sort(key=lambda pair: (-pair[0], str(pair[1].get("rel_path", ""))))
    return [pair[1] for pair in scored[:limit]]
