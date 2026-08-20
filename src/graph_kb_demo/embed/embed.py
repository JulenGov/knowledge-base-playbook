# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Chunk + embed + persist surfaces."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .chunk import (
    DEFAULT_MAX_CHARS,
    DEFAULT_OVERLAP_CHARS,
    Chunk,
    check_coverage,
    chunk_text,
)
from .client import DatabricksEmbedClient
from .store import VectorStore

DEFAULT_BATCH_SIZE: int = 32
CHUNKER_VERSION: str = "hybrid-char-v1"
_TOKEN_RE = re.compile(r"\w+")


@dataclass(frozen=True)
class EmbedResult:
    doc_id: str
    n_chunks: int
    coverage_pct: float
    chunk_ids: list[str] = field(default_factory=list)
    chunks: list[Chunk] = field(default_factory=list)


def _chunk_ids(doc_id: str, chunks: list[Chunk]) -> list[str]:
    return [f"{doc_id}::chunk_{c.ordinal}" for c in chunks]


def build_chunk_metadata(
    *,
    doc_id: str,
    chunk: Chunk,
    total_chunks: int,
    base_metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        **dict(base_metadata or {}),
        "doc_id": doc_id,
        "chunk_index": chunk.ordinal,
        "total_chunks": total_chunks,
        "start_offset": chunk.start_offset,
        "end_offset": chunk.end_offset,
        "section_path": " > ".join(chunk.section_path),
        "section_depth": len(chunk.section_path),
        "chunker_version": CHUNKER_VERSION,
        "char_count": len(chunk.text),
        "token_count": len(_TOKEN_RE.findall(chunk.text)),
    }


def embed_document(
    *,
    doc_id: str,
    markdown: str,
    store: VectorStore,
    client: DatabricksEmbedClient,
    metadata: dict[str, Any] | None = None,
    max_chars: int = DEFAULT_MAX_CHARS,
    overlap_chars: int = DEFAULT_OVERLAP_CHARS,
    batch_size: int = DEFAULT_BATCH_SIZE,
) -> EmbedResult:
    chunks = chunk_text(markdown, max_chars=max_chars, overlap_chars=overlap_chars)
    coverage = check_coverage(markdown, chunks)
    if not coverage.passed:
        raise RuntimeError(
            f"chunk coverage failed for {doc_id}: {coverage.coverage_pct:.2f}% covered, gaps={coverage.gaps[:3]}"
        )
    if not chunks:
        return EmbedResult(doc_id=doc_id, n_chunks=0, coverage_pct=100.0, chunk_ids=[])

    chunk_ids = _chunk_ids(doc_id, chunks)
    base_meta = dict(metadata or {})
    texts = [c.text for c in chunks]
    metadatas = [
        build_chunk_metadata(
            doc_id=doc_id,
            chunk=c,
            total_chunks=len(chunks),
            base_metadata=base_meta,
        )
        for c in chunks
    ]

    all_embeddings: list[list[float]] = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        all_embeddings.extend(client.embed_texts(batch))

    store.add(
        chunk_ids=chunk_ids,
        embeddings=all_embeddings,
        texts=texts,
        metadatas=metadatas,
    )
    return EmbedResult(
        doc_id=doc_id,
        n_chunks=len(chunks),
        coverage_pct=coverage.coverage_pct,
        chunk_ids=chunk_ids,
        chunks=chunks,
    )


def already_embedded_doc_ids(store: VectorStore) -> set[str]:
    return {str(d) for d in store.doc_ids_present() if d}
