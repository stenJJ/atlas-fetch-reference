"""Conservative duplicate detection for downloaded media files.

NEW reference implementation for this portfolio, demonstrating the two-tier
duplicate-detection approach used in a private video-download-manager project:
an exact, cheap check first (full-content SHA-256), and only when that doesn't
match, a cheap *candidate* filter before any more expensive comparison would run.
This module stops at the candidate-filter stage; it deliberately does not claim
to do perceptual/frame-level video comparison, which needs a real decoder
(e.g. ffmpeg) and is out of scope for a from-scratch demo.

Design goals demonstrated here:
- Exact duplicates are never guessed: two files are only called identical if their
  full-content SHA-256 matches, computed in fixed-size chunks so this doesn't load
  an entire large file into memory at once.
- Everything else is a *candidate for review*, not an automatic duplicate: same
  reported duration + size within a tolerance band is treated as "worth a human or
  a deeper check", never as grounds to silently delete anything.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

CHUNK_SIZE = 1024 * 1024


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        while True:
            chunk = handle.read(CHUNK_SIZE)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True)
class MediaRecord:
    path: Path
    sha256: str
    duration_s: float
    size_bytes: int


def exact_duplicates(records: list[MediaRecord]) -> dict[str, list[Path]]:
    """Group records that are byte-for-byte identical."""
    groups: dict[str, list[Path]] = {}
    for record in records:
        groups.setdefault(record.sha256, []).append(record.path)
    return {digest: paths for digest, paths in groups.items() if len(paths) > 1}


def review_candidates(
    records: list[MediaRecord],
    duration_tolerance_s: float = 1.0,
    size_tolerance_ratio: float = 0.05,
) -> list[tuple[Path, Path]]:
    """Find pairs that are *not* exact duplicates but are close enough in duration
    and size to be worth a closer look (e.g. a re-encode of the same source).

    This never claims these pairs ARE duplicates -- only that a human or a deeper,
    format-aware comparison (out of scope here) should look at them.
    """
    exact = {d for paths in exact_duplicates(records).values() for d in paths}
    candidates = [r for r in records if r.path not in exact]
    pairs = []
    for i, a in enumerate(candidates):
        for b in candidates[i + 1 :]:
            if abs(a.duration_s - b.duration_s) > duration_tolerance_s:
                continue
            bigger = max(a.size_bytes, b.size_bytes) or 1
            if abs(a.size_bytes - b.size_bytes) / bigger > size_tolerance_ratio:
                continue
            pairs.append((a.path, b.path))
    return pairs
