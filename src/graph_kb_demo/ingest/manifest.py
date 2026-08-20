# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Append-only ingest manifest primitives."""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any


class IngestStatus(StrEnum):
    TRIAGED = "triaged"
    PARSED = "parsed"
    FAILED = "failed"
    DEFERRED = "deferred"


@dataclass(slots=True)
class ManifestEntry:
    doc_id: str
    source_path: str
    status: IngestStatus
    payload: dict[str, Any]
    timestamp_utc: str

    @classmethod
    def now(
        cls,
        *,
        doc_id: str,
        source_path: str,
        status: IngestStatus,
        payload: dict[str, Any],
    ) -> ManifestEntry:
        return cls(
            doc_id=doc_id,
            source_path=source_path,
            status=status,
            payload=payload,
            timestamp_utc=datetime.now(tz=UTC).isoformat(),
        )

    def to_jsonl(self) -> str:
        return json.dumps(
            {
                "doc_id": self.doc_id,
                "source_path": self.source_path,
                "status": self.status.value,
                "payload": self.payload,
                "timestamp_utc": self.timestamp_utc,
            },
            ensure_ascii=False,
            sort_keys=True,
        )

    @classmethod
    def from_jsonl(cls, line: str) -> ManifestEntry:
        raw = json.loads(line)
        return cls(
            doc_id=raw["doc_id"],
            source_path=raw["source_path"],
            status=IngestStatus(raw["status"]),
            payload=raw.get("payload", {}),
            timestamp_utc=raw["timestamp_utc"],
        )


class ManifestStore:
    __slots__ = ("_path",)

    def __init__(self, path: Path) -> None:
        self._path = path

    def append(self, entry: ManifestEntry) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as f:
            f.write(entry.to_jsonl() + "\n")

    def iter_entries(self) -> Iterator[ManifestEntry]:
        if not self._path.exists():
            return
        with self._path.open(encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    yield ManifestEntry.from_jsonl(line)
