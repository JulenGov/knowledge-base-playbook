# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Corpus-wide embedding orchestrator."""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .chunk import DEFAULT_MAX_CHARS, DEFAULT_OVERLAP_CHARS
from .client import DatabricksEmbedClient
from .embed import (
    CHUNKER_VERSION,
    DEFAULT_BATCH_SIZE,
    already_embedded_doc_ids,
    build_chunk_metadata,
    embed_document,
)
from .store import ChromaVectorStore


@dataclass(frozen=True)
class EmbedCorpusResult:
    n_docs_scanned: int
    n_docs_embedded: int
    n_docs_skipped: int
    n_chunks_added: int
    failed: list[tuple[str, str]]
    forced: bool


def _load_triage_map(triage_csv: Path) -> dict[str, dict[str, str]]:
    if not triage_csv.exists():
        return {}
    with triage_csv.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    out: dict[str, dict[str, str]] = {}
    for row in rows:
        doc_id = str(row.get("doc_id", "")).strip()
        if doc_id:
            out[doc_id] = row
    return out


def _append_manifest(manifest_path: Path, payload: dict[str, Any]) -> None:
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    line = dict(payload)
    line["timestamp_utc"] = datetime.now(tz=UTC).isoformat()
    with manifest_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(line, ensure_ascii=False, sort_keys=True) + "\n")


def embed_corpus(
    *,
    parsed_dir: Path,
    triage_csv: Path,
    embeddings_dir: Path,
    embed_manifest_path: Path,
    chunk_manifest_path: Path | None = None,
    summary_path: Path,
    host: str | None = None,
    token: str | None = None,
    endpoint: str | None = None,
    force: bool = False,
    max_chars: int = DEFAULT_MAX_CHARS,
    overlap_chars: int = DEFAULT_OVERLAP_CHARS,
    batch_size: int = DEFAULT_BATCH_SIZE,
) -> EmbedCorpusResult:
    if not parsed_dir.is_dir():
        return EmbedCorpusResult(0, 0, 0, 0, [("ALL", f"missing parsed dir: {parsed_dir}")], forced=force)

    store = ChromaVectorStore(root=embeddings_dir)
    client = DatabricksEmbedClient(host=host, token=token, endpoint=endpoint)
    triage = _load_triage_map(triage_csv)
    md_paths = sorted(parsed_dir.glob("*.md"))
    already = set() if force else already_embedded_doc_ids(store)

    n_embedded = 0
    n_skipped = 0
    n_chunks = 0
    failed: list[tuple[str, str]] = []

    for md_path in md_paths:
        doc_id = md_path.stem
        if doc_id in already and not force:
            n_skipped += 1
            _append_manifest(
                embed_manifest_path,
                {
                    "doc_id": doc_id,
                    "source_path": str(md_path),
                    "status": "skipped",
                    "reason": "already_embedded",
                },
            )
            continue

        if force:
            store.delete_by_doc(doc_id)

        row = triage.get(doc_id, {})
        per_chunk_meta: dict[str, Any] = {
            "doc_id": doc_id,
            "file_name": row.get("file_name", ""),
            "source_path": row.get("source_path", ""),
            "route": row.get("route", ""),
            "route_reason": row.get("route_reason", ""),
            "title_hint": row.get("title_hint", ""),
            "published_date_hint": row.get("published_date_hint", ""),
            "organisation_hint": row.get("organisation_hint", ""),
        }
        markdown = md_path.read_text(encoding="utf-8")
        try:
            result = embed_document(
                doc_id=doc_id,
                markdown=markdown,
                store=store,
                client=client,
                metadata=per_chunk_meta,
                max_chars=max_chars,
                overlap_chars=overlap_chars,
                batch_size=batch_size,
            )
            n_embedded += 1
            n_chunks += result.n_chunks
            _append_manifest(
                embed_manifest_path,
                {
                    "doc_id": doc_id,
                    "source_path": str(md_path),
                    "status": "embedded",
                    "n_chunks": result.n_chunks,
                    "coverage_pct": result.coverage_pct,
                },
            )
            if chunk_manifest_path is not None:
                for chunk in result.chunks:
                    _append_manifest(
                        chunk_manifest_path,
                        {
                            "chunk_id": f"{doc_id}::chunk_{chunk.ordinal}",
                            "status": "embedded",
                            **build_chunk_metadata(
                                doc_id=doc_id,
                                chunk=chunk,
                                total_chunks=result.n_chunks,
                                base_metadata=per_chunk_meta,
                            ),
                        },
                    )
        except (RuntimeError, ValueError, OSError) as exc:
            msg = f"{type(exc).__name__}: {exc}"
            failed.append((doc_id, msg))
            _append_manifest(
                embed_manifest_path,
                {
                    "doc_id": doc_id,
                    "source_path": str(md_path),
                    "status": "failed",
                    "error": msg,
                },
            )

    summary = {
        "docs_scanned": len(md_paths),
        "docs_embedded": n_embedded,
        "docs_skipped": n_skipped,
        "chunks_added": n_chunks,
        "failed": len(failed),
        "forced": force,
        "vector_store_count": store.count(),
        "chunker_version": CHUNKER_VERSION,
        "chunk_manifest_path": str(chunk_manifest_path) if chunk_manifest_path else None,
    }
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return EmbedCorpusResult(
        n_docs_scanned=len(md_paths),
        n_docs_embedded=n_embedded,
        n_docs_skipped=n_skipped,
        n_chunks_added=n_chunks,
        failed=failed,
        forced=force,
    )
