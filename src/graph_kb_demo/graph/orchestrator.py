# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Corpus-wide graph build orchestration."""

from __future__ import annotations

import csv
import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from graph_kb_demo.embed.store import ChromaVectorStore

from .build import build_graph, project_to_documents
from .io import save_graph

_TOKEN_RE = re.compile(r"\w+")
_STOPWORDS = frozenset(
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
        "with",
        "what",
        "which",
        "when",
    }
)


@dataclass(frozen=True)
class GraphBuildResult:
    docs: int
    chunks: int
    graph_nodes: int
    graph_edges: int
    projection_nodes: int
    projection_edges: int
    semantic_edges: int
    lexical_edges: int
    graph_path: Path
    projection_path: Path
    summary_path: Path


def _sha256(path: Path) -> str | None:
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _load_csv(path: Path) -> dict[str, dict[str, str]]:
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8", newline="") as handle:
        return {row["doc_id"]: row for row in csv.DictReader(handle) if row.get("doc_id")}


def _load_jsonl(path: Path) -> dict[str, dict[str, Any]]:
    records: dict[str, dict[str, Any]] = {}
    if not path.is_file():
        return records
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                record = json.loads(line)
                if record.get("chunk_id"):
                    records[str(record["chunk_id"])] = record
    return records


def _semantic_pairs(
    records: list[dict[str, Any]],
    *,
    store: ChromaVectorStore,
    k: int,
    threshold: float,
) -> list[tuple[str, str, float]]:
    if len(records) < 2:
        return []
    query_results = store.query_many(
        embeddings=[record["embedding"] for record in records],
        k=max(20, k * 10),
    )
    doc_ids = {str(record["chunk_id"]): str(record["doc_id"]) for record in records}
    pair_scores: dict[tuple[str, str], float] = {}
    for record, neighbours in zip(records, query_results, strict=True):
        source = str(record["chunk_id"])
        selected = 0
        for neighbour in neighbours:
            target = str(neighbour.chunk_id)
            score = 1.0 - float(neighbour.distance)
            if target == source or doc_ids.get(target) == doc_ids.get(source):
                continue
            if score < threshold:
                break
            pair = tuple(sorted((source, target)))
            pair_scores[pair] = max(pair_scores.get(pair, score), score)
            selected += 1
            if selected >= k:
                break
    return [(left, right, round(score, 6)) for (left, right), score in sorted(pair_scores.items())]


def _tokens(text: str) -> set[str]:
    return {
        token
        for token in _TOKEN_RE.findall(text.lower())
        if len(token) > 2 and token not in _STOPWORDS
    }


def _lexical_pairs(
    records: list[dict[str, Any]],
    *,
    k: int,
    min_score: float,
    max_document_frequency_ratio: float = 0.05,
) -> list[tuple[str, str, float]]:
    token_sets = [_tokens(str(record.get("text", ""))) for record in records]
    document_frequency: Counter[str] = Counter()
    for tokens in token_sets:
        document_frequency.update(tokens)
    max_df = max(2, int(len(records) * max_document_frequency_ratio))
    postings: dict[str, list[int]] = defaultdict(list)
    for index, tokens in enumerate(token_sets):
        for token in tokens:
            if document_frequency[token] <= max_df:
                postings[token].append(index)

    pair_scores: dict[tuple[str, str], float] = {}
    chunk_ids = [str(record["chunk_id"]) for record in records]
    doc_ids = [str(record["doc_id"]) for record in records]
    for index, tokens in enumerate(token_sets):
        if not tokens:
            continue
        rare_tokens = sorted(
            (token for token in tokens if document_frequency[token] <= max_df),
            key=lambda token: (document_frequency[token], token),
        )[:32]
        candidates: set[int] = set()
        for token in rare_tokens:
            candidates.update(postings.get(token, []))
        scored: list[tuple[float, str, int]] = []
        for candidate in candidates:
            if candidate == index or doc_ids[candidate] == doc_ids[index]:
                continue
            shared = len(tokens & token_sets[candidate])
            if not shared:
                continue
            score = shared / math.sqrt(len(tokens) * len(token_sets[candidate]))
            if score >= min_score:
                scored.append((score, chunk_ids[candidate], candidate))
        for score, _, candidate in sorted(scored, key=lambda item: (-item[0], item[1]))[:k]:
            pair = tuple(sorted((chunk_ids[index], chunk_ids[candidate])))
            pair_scores[pair] = max(pair_scores.get(pair, score), score)
    return [(left, right, round(score, 6)) for (left, right), score in sorted(pair_scores.items())]


def build_graph_corpus(
    *,
    parsed_dir: Path,
    triage_csv: Path,
    chunk_manifest_path: Path,
    embeddings_dir: Path,
    output_dir: Path,
    semantic_k: int = 5,
    semantic_threshold: float = 0.55,
    lexical_k: int = 3,
    lexical_min_score: float = 0.10,
) -> GraphBuildResult:
    triage = _load_csv(triage_csv)
    manifest = _load_jsonl(chunk_manifest_path)
    documents: list[dict[str, Any]] = []
    for markdown_path in sorted(parsed_dir.glob("*.md")):
        doc_id = markdown_path.stem
        documents.append({"doc_id": doc_id, **triage.get(doc_id, {})})

    store = ChromaVectorStore(root=embeddings_dir)
    stored_records = list(store.iter_embedding_records())
    chunks: list[dict[str, Any]] = []
    for chunk_id, text, store_metadata, embedding in stored_records:
        metadata = {**store_metadata, **manifest.get(chunk_id, {})}
        doc_id = str(metadata.get("doc_id") or chunk_id.split("::", 1)[0])
        chunks.append(
            {
                "chunk_id": chunk_id,
                "doc_id": doc_id,
                "text": text,
                "embedding": embedding,
                **metadata,
            }
        )
    chunks.sort(key=lambda record: str(record["chunk_id"]))

    semantic_edges = _semantic_pairs(
        chunks,
        store=store,
        k=semantic_k,
        threshold=semantic_threshold,
    )
    lexical_edges = _lexical_pairs(
        chunks,
        k=lexical_k,
        min_score=lexical_min_score,
    )
    graph = build_graph(
        documents,
        chunks,
        semantic_edges=semantic_edges,
        lexical_edges=lexical_edges,
    )
    projection = project_to_documents(graph)

    output_dir.mkdir(parents=True, exist_ok=True)
    graph_path = output_dir / "graph.json"
    projection_path = output_dir / "document_projection.json"
    summary_path = output_dir / "graph_summary.json"
    save_graph(graph, graph_path)
    save_graph(projection, projection_path)

    node_counts = Counter(str(data.get("node_type", "unknown")) for _, data in graph.nodes(data=True))
    edge_counts = Counter(str(data.get("relation", "unknown")) for _, _, data in graph.edges(data=True))
    summary = {
        "status": "complete",
        "timestamp_utc": datetime.now(tz=UTC).isoformat(),
        "documents": len(documents),
        "chunks": len(chunks),
        "vector_store_count": store.count(),
        "graph_nodes": graph.number_of_nodes(),
        "graph_edges": graph.number_of_edges(),
        "graph_node_counts": dict(sorted(node_counts.items())),
        "graph_edge_counts": dict(sorted(edge_counts.items())),
        "projection_nodes": projection.number_of_nodes(),
        "projection_edges": projection.number_of_edges(),
        "semantic_edges": len(semantic_edges),
        "lexical_edges": len(lexical_edges),
        "parameters": {
            "semantic_k": semantic_k,
            "semantic_threshold": semantic_threshold,
            "lexical_k": lexical_k,
            "lexical_min_score": lexical_min_score,
        },
        "inputs": {
            "triage_sha256": _sha256(triage_csv),
            "chunk_manifest_sha256": _sha256(chunk_manifest_path),
        },
    }
    summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")
    manifest_path = output_dir / "graph_manifest.jsonl"
    with manifest_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(summary, sort_keys=True) + "\n")

    return GraphBuildResult(
        docs=len(documents),
        chunks=len(chunks),
        graph_nodes=graph.number_of_nodes(),
        graph_edges=graph.number_of_edges(),
        projection_nodes=projection.number_of_nodes(),
        projection_edges=projection.number_of_edges(),
        semantic_edges=len(semantic_edges),
        lexical_edges=len(lexical_edges),
        graph_path=graph_path,
        projection_path=projection_path,
        summary_path=summary_path,
    )
