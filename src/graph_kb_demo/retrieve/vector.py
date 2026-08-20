# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Dense/BM25 retrieval with optional cross-encoder reranking."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from graph_kb_demo.embed.client import DatabricksEmbedClient
from graph_kb_demo.embed.store import ChromaVectorStore, Neighbour

DEFAULT_RERANKER_MODEL: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
_RERANK_OVER_FETCH: int = 4

_TOKEN_RE = re.compile(r"\w+")
_STOPWORDS: frozenset[str] = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "but",
        "by",
        "for",
        "from",
        "has",
        "have",
        "how",
        "in",
        "into",
        "is",
        "it",
        "of",
        "on",
        "or",
        "the",
        "to",
        "vs",
        "with",
        "what",
        "which",
        "why",
        "when",
        "do",
        "does",
    }
)


def _tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN_RE.findall(text.lower()) if t not in _STOPWORDS and len(t) > 1]


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: str
    text: str
    score: float
    doc_id: str
    metadata: dict[str, Any] = field(default_factory=dict)
    rerank_score: float | None = None


def _neighbour_to_chunk(n: Neighbour) -> RetrievedChunk:
    meta = dict(n.metadata)
    similarity = 1.0 - float(n.distance)
    text = str(meta.pop("document", "")) if "document" in meta else ""
    return RetrievedChunk(
        chunk_id=n.chunk_id,
        text=text,
        score=round(similarity, 6),
        doc_id=str(meta.get("doc_id", "")),
        metadata=meta,
    )


class VectorRetriever:
    __slots__ = ("_client", "_rerank_batch_size", "_reranker", "_reranker_model", "_store")

    def __init__(
        self,
        store: ChromaVectorStore,
        *,
        client: DatabricksEmbedClient | None = None,
        reranker_model: str | None = DEFAULT_RERANKER_MODEL,
        rerank_batch_size: int | None = None,
    ) -> None:
        self._store = store
        self._client = client or DatabricksEmbedClient()
        self._reranker_model = reranker_model
        self._rerank_batch_size = rerank_batch_size
        self._reranker: Any = None

    def _ensure_reranker(self) -> Any | None:
        if self._reranker_model is None:
            return None
        if self._reranker is None:
            from sentence_transformers import CrossEncoder

            self._reranker = CrossEncoder(self._reranker_model)
        return self._reranker

    def search(self, query: str, *, k: int = 5, rerank: bool = False) -> list[RetrievedChunk]:
        if not query.strip():
            return []
        query_embedding = self._client.embed_texts([query])[0]
        if not rerank:
            neighbours = self._store.query(embedding=query_embedding, k=k, where=None)
            return [_neighbour_to_chunk(n) for n in neighbours]

        reranker = self._ensure_reranker()
        if reranker is None:
            neighbours = self._store.query(embedding=query_embedding, k=k, where=None)
            return [_neighbour_to_chunk(n) for n in neighbours]

        over_k = max(k * _RERANK_OVER_FETCH, k)
        neighbours = self._store.query(embedding=query_embedding, k=over_k, where=None)
        candidates = [_neighbour_to_chunk(n) for n in neighbours]
        if not candidates:
            return []
        pairs = [(query, c.text) for c in candidates]
        scores = reranker.predict(
            pairs,
            batch_size=self._rerank_batch_size or len(pairs),
            show_progress_bar=False,
        )
        rescored = [
            RetrievedChunk(
                chunk_id=c.chunk_id,
                text=c.text,
                score=c.score,
                doc_id=c.doc_id,
                metadata=c.metadata,
                rerank_score=float(s),
            )
            for c, s in zip(candidates, scores, strict=True)
        ]
        rescored.sort(key=lambda c: (c.rerank_score or 0.0, c.score), reverse=True)
        return rescored[:k]


class BM25Retriever:
    __slots__ = ("_bm25", "_chunks")

    def __init__(self, store: ChromaVectorStore) -> None:
        from rank_bm25 import BM25Okapi

        chunks = list(store.iter_chunks())
        self._chunks = chunks
        tokenized = [_tokenize(text) for _, text in chunks]
        self._bm25 = BM25Okapi(tokenized) if tokenized else None

    def search(self, query: str, *, k: int = 5) -> list[RetrievedChunk]:
        if not query.strip() or self._bm25 is None:
            return []
        scores = self._bm25.get_scores(_tokenize(query))
        ranked = sorted(range(len(scores)), key=lambda i: float(scores[i]), reverse=True)[:k]
        out: list[RetrievedChunk] = []
        for idx in ranked:
            chunk_id, text = self._chunks[idx]
            doc_id = chunk_id.split("::", 1)[0] if "::" in chunk_id else ""
            out.append(
                RetrievedChunk(
                    chunk_id=chunk_id,
                    text=text,
                    score=float(scores[idx]),
                    doc_id=doc_id,
                    metadata={},
                )
            )
        return out
