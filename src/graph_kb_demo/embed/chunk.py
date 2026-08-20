# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Hybrid chunking with full-document coverage invariant."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

DEFAULT_MAX_CHARS: int = 3000
DEFAULT_OVERLAP_CHARS: int = 400

_HEADING_RE = re.compile(r"\n#{1,6}\s+[^\n]+\n")
_HEADING_LINE_RE = re.compile(r"(?m)^(#{1,6})\s+(.+?)\s*$")
_PARAGRAPH_RE = re.compile(r"\n\s*\n")
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")


@dataclass(frozen=True)
class Chunk:
    text: str
    start_offset: int
    end_offset: int
    ordinal: int
    section_path: tuple[str, ...] = ()


@dataclass(frozen=True)
class CoverageResult:
    passed: bool
    total_chars: int
    covered_chars: int
    gaps: list[tuple[int, int]] = field(default_factory=list)

    @property
    def coverage_pct(self) -> float:
        if self.total_chars == 0:
            return 100.0
        return 100.0 * self.covered_chars / self.total_chars


def _find_break_points(text: str) -> list[int]:
    points: set[int] = set()
    for rx in (_HEADING_RE, _PARAGRAPH_RE, _SENTENCE_RE):
        for m in rx.finditer(text):
            points.add(m.start())
    return sorted(points)


def _choose_split(start: int, target_end: int, break_points: list[int]) -> int:
    min_acceptable = start + int(0.8 * (target_end - start))
    candidates = [p for p in break_points if min_acceptable <= p <= target_end]
    if candidates:
        return candidates[-1]
    return target_end


def _section_path_at(text: str, offset: int) -> tuple[str, ...]:
    stack: list[str] = []
    for match in _HEADING_LINE_RE.finditer(text):
        if match.start() > offset:
            break
        level = len(match.group(1))
        stack = stack[: level - 1]
        stack.append(match.group(2).strip())
    return tuple(stack)


def chunk_text(
    text: str,
    *,
    max_chars: int = DEFAULT_MAX_CHARS,
    overlap_chars: int = DEFAULT_OVERLAP_CHARS,
) -> list[Chunk]:
    if not text:
        return []
    if max_chars <= 0:
        raise ValueError("max_chars must be positive")
    if overlap_chars < 0 or overlap_chars >= max_chars:
        raise ValueError("overlap_chars must be in [0, max_chars)")

    n = len(text)
    if n <= max_chars:
        return [
            Chunk(
                text=text,
                start_offset=0,
                end_offset=n,
                ordinal=0,
                section_path=_section_path_at(text, 0),
            )
        ]

    breaks = _find_break_points(text)
    chunks: list[Chunk] = []
    start = 0
    ordinal = 0
    while start < n:
        target_end = min(start + max_chars, n)
        end = _choose_split(start, target_end, breaks) if target_end < n else n
        if end <= start:
            end = min(start + max_chars, n)
        chunks.append(Chunk(text=text[start:end], start_offset=start, end_offset=end, ordinal=ordinal))
        ordinal += 1
        if end >= n:
            break
        start = max(end - overlap_chars, end - max_chars + 1)
    return [
        Chunk(
            text=chunk.text,
            start_offset=chunk.start_offset,
            end_offset=chunk.end_offset,
            ordinal=chunk.ordinal,
            section_path=_section_path_at(text, chunk.start_offset),
        )
        for chunk in chunks
    ]


def check_coverage(text: str, chunks: list[Chunk]) -> CoverageResult:
    if not text:
        return CoverageResult(passed=True, total_chars=0, covered_chars=0)
    n = len(text)
    intervals = sorted((c.start_offset, c.end_offset) for c in chunks)
    covered = 0
    gaps: list[tuple[int, int]] = []
    cursor = 0
    for start, end in intervals:
        if start > cursor:
            gaps.append((cursor, start))
        if end > cursor:
            covered += end - max(cursor, start)
            cursor = end
    if cursor < n:
        gaps.append((cursor, n))
    return CoverageResult(passed=not gaps, total_chars=n, covered_chars=covered, gaps=gaps)
