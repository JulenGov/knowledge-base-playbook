# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Vector store protocol + ChromaDB implementation."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, runtime_checkable


@dataclass(frozen=True)
class Neighbour:
    chunk_id: str
    distance: float
    metadata: dict[str, Any]


@runtime_checkable
class VectorStore(Protocol):
    def add(
        self,
        *,
        chunk_ids: Sequence[str],
        embeddings: Sequence[Sequence[float]],
        texts: Sequence[str],
        metadatas: Sequence[dict[str, Any]],
    ) -> None: ...

    def query(
        self,
        *,
        embedding: Sequence[float],
        k: int = 5,
        where: dict[str, Any] | None = None,
    ) -> list[Neighbour]: ...

    def delete_by_doc(self, doc_id: str) -> int: ...

    def count(self) -> int: ...

    def doc_ids_present(self) -> set[str]: ...

    def iter_chunks(self) -> Iterator[tuple[str, str]]: ...

    def iter_records(self) -> Iterator[tuple[str, str, dict[str, Any]]]: ...

    def iter_embedding_records(
        self,
    ) -> Iterator[tuple[str, str, dict[str, Any], list[float]]]: ...

    def query_many(
        self,
        *,
        embeddings: Sequence[Sequence[float]],
        k: int = 20,
    ) -> list[list[Neighbour]]: ...

    def update_metadata(
        self,
        *,
        chunk_ids: Sequence[str],
        metadatas: Sequence[dict[str, Any]],
    ) -> None: ...


class ChromaVectorStore:
    __slots__ = ("_client", "_collection", "_collection_name", "_root")

    def __init__(self, root: Path, *, collection_name: str = "chunks") -> None:
        self._root = root
        self._collection_name = collection_name
        self._client: Any = None
        self._collection: Any = None

    def _ensure_collection(self) -> Any:
        if self._collection is not None:
            return self._collection
        import chromadb

        self._root.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=str(self._root))
        self._collection = self._client.get_or_create_collection(
            name=self._collection_name,
            metadata={"hnsw:space": "cosine"},
        )
        return self._collection

    def add(
        self,
        *,
        chunk_ids: Sequence[str],
        embeddings: Sequence[Sequence[float]],
        texts: Sequence[str],
        metadatas: Sequence[dict[str, Any]],
    ) -> None:
        if not chunk_ids:
            return
        coll = self._ensure_collection()
        coll.upsert(
            ids=list(chunk_ids),
            embeddings=[list(e) for e in embeddings],
            documents=list(texts),
            metadatas=list(metadatas),
        )

    def query(
        self,
        *,
        embedding: Sequence[float],
        k: int = 5,
        where: dict[str, Any] | None = None,
    ) -> list[Neighbour]:
        coll = self._ensure_collection()
        result = coll.query(
            query_embeddings=[list(embedding)],
            n_results=k,
            where=where,
            include=["metadatas", "distances", "documents"],
        )
        ids = result.get("ids", [[]])[0]
        distances = result.get("distances", [[]])[0]
        metadatas = result.get("metadatas", [[]])[0] or [{} for _ in ids]
        documents = result.get("documents", [[]])[0] or ["" for _ in ids]
        return [
            Neighbour(
                chunk_id=cid,
                distance=float(d),
                metadata={**dict(m or {}), "document": str(doc or "")},
            )
            for cid, d, m, doc in zip(ids, distances, metadatas, documents, strict=True)
        ]

    def query_many(
        self,
        *,
        embeddings: Sequence[Sequence[float]],
        k: int = 20,
    ) -> list[list[Neighbour]]:
        if not embeddings:
            return []
        coll = self._ensure_collection()
        results: list[list[Neighbour]] = []
        # Query variables include the embedding dimensions; the local
        # SQLite-backed Chroma implementation has a much smaller limit than
        # the collection write API.
        batch_size = 8
        for start in range(0, len(embeddings), batch_size):
            result = coll.query(
                query_embeddings=[list(e) for e in embeddings[start : start + batch_size]],
                n_results=k,
                include=["metadatas", "distances", "documents"],
            )
            ids_batch = result.get("ids", []) or []
            distances_batch = result.get("distances", []) or []
            metadatas_batch = result.get("metadatas", []) or []
            documents_batch = result.get("documents", []) or []
            for ids, distances, metadatas, documents in zip(
                ids_batch,
                distances_batch,
                metadatas_batch,
                documents_batch,
                strict=True,
            ):
                results.append(
                    [
                        Neighbour(
                            chunk_id=cid,
                            distance=float(distance),
                            metadata={**dict(metadata or {}), "document": str(document or "")},
                        )
                        for cid, distance, metadata, document in zip(
                            ids,
                            distances,
                            metadatas or [{} for _ in ids],
                            documents or ["" for _ in ids],
                            strict=True,
                        )
                    ]
                )
        return results

    def delete_by_doc(self, doc_id: str) -> int:
        coll = self._ensure_collection()
        existing = coll.get(where={"doc_id": doc_id})
        ids = existing.get("ids", [])
        if not ids:
            return 0
        coll.delete(ids=ids)
        return len(ids)

    def count(self) -> int:
        coll = self._ensure_collection()
        return int(coll.count())

    def doc_ids_present(self) -> set[str]:
        coll = self._ensure_collection()
        if coll.count() == 0:
            return set()
        raw = coll.get(include=["metadatas"])
        metas = raw.get("metadatas") or []
        return {str(m.get("doc_id")) for m in metas if m and m.get("doc_id")}

    def iter_chunks(self) -> Iterator[tuple[str, str]]:
        coll = self._ensure_collection()
        got = coll.get(include=["documents"])
        ids = got.get("ids", []) or []
        docs = got.get("documents", []) or []
        for cid, text in zip(ids, docs, strict=True):
            yield cid, text or ""

    def iter_records(self) -> Iterator[tuple[str, str, dict[str, Any]]]:
        coll = self._ensure_collection()
        got = coll.get(include=["documents", "metadatas"])
        ids = got.get("ids", []) or []
        docs = got.get("documents", []) or []
        metas = got.get("metadatas", []) or []
        for cid, text, metadata in zip(ids, docs, metas, strict=True):
            yield cid, text or "", dict(metadata or {})

    def iter_embedding_records(
        self,
    ) -> Iterator[tuple[str, str, dict[str, Any], list[float]]]:
        coll = self._ensure_collection()
        got = coll.get(include=["documents", "metadatas", "embeddings"])
        ids = got.get("ids", []) or []
        docs = got.get("documents", []) or []
        metas = got.get("metadatas", []) or []
        embeddings = got.get("embeddings")
        if embeddings is None:
            raise RuntimeError("vector store did not return embeddings")
        for cid, text, metadata, embedding in zip(ids, docs, metas, embeddings, strict=True):
            yield cid, text or "", dict(metadata or {}), [float(value) for value in embedding]

    def update_metadata(
        self,
        *,
        chunk_ids: Sequence[str],
        metadatas: Sequence[dict[str, Any]],
    ) -> None:
        if not chunk_ids:
            return
        if len(chunk_ids) != len(metadatas):
            raise ValueError("chunk_ids and metadatas must have equal lengths")
        collection = self._ensure_collection()
        # Chroma exposes a runtime-dependent maximum batch size. Keep this
        # comfortably below the smallest supported limit so enrichment works
        # across local and managed Chroma versions.
        batch_size = 1000
        for start in range(0, len(chunk_ids), batch_size):
            collection.update(
                ids=list(chunk_ids[start : start + batch_size]),
                metadatas=[dict(metadata) for metadata in metadatas[start : start + batch_size]],
            )
