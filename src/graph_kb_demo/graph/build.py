# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Build a typed chunk graph and a weighted document projection."""

from __future__ import annotations

import math
import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from itertools import combinations
from typing import Any

import networkx as nx

from .edges import Confidence, add_edge

_SLUG_RE = re.compile(r"[^a-z0-9]+")


def _slug(value: str) -> str:
    return _SLUG_RE.sub("_", value.lower().strip()).strip("_")[:120] or "unknown"


def _doc_node(doc_id: str) -> str:
    return f"doc::{doc_id}"


def _chunk_node(chunk_id: str) -> str:
    return f"chunk::{chunk_id}"


def _facet_node(kind: str, value: str) -> str:
    return f"facet::{kind}::{_slug(value)}"


def _metadata_attrs(row: Mapping[str, Any]) -> dict[str, Any]:
    attrs: dict[str, Any] = {"node_type": "document"}
    for key in (
        "doc_id",
        "source_path",
        "file_name",
        "extension",
        "sha256",
        "title_hint",
        "published_date_hint",
        "organisation_hint",
        "route",
        "route_reason",
        "has_table_hint",
        "parse_success",
    ):
        value = row.get(key)
        if value not in (None, ""):
            attrs[key] = value
    return attrs


def build_graph(
    documents: Iterable[Mapping[str, Any]],
    chunks: Iterable[Mapping[str, Any]],
    *,
    semantic_edges: Iterable[tuple[str, str, float]] = (),
    lexical_edges: Iterable[tuple[str, str, float]] = (),
) -> nx.MultiDiGraph:
    """Build the heterogeneous corpus graph from deterministic records."""
    graph = nx.MultiDiGraph()
    chunks_by_doc: dict[str, list[Mapping[str, Any]]] = defaultdict(list)

    for row in sorted(documents, key=lambda item: str(item.get("doc_id", ""))):
        doc_id = str(row["doc_id"])
        graph.add_node(_doc_node(doc_id), **_metadata_attrs(row))
        for field, relation in (("route", "has_route"), ("organisation_hint", "has_organisation")):
            value = str(row.get(field, "")).strip()
            if not value:
                continue
            facet = _facet_node(field, value)
            graph.add_node(facet, node_type="facet", facet_type=field, value=value)
            add_edge(
                graph,
                _doc_node(doc_id),
                facet,
                relation=relation,
                confidence=Confidence.INFERRED,
                provenance={"source": "triage_manifest", "field": field},
            )

    for chunk in sorted(chunks, key=lambda item: str(item["chunk_id"])):
        chunk_id = str(chunk["chunk_id"])
        doc_id = str(chunk["doc_id"])
        attrs = {
            "node_type": "chunk",
            "chunk_id": chunk_id,
            "doc_id": doc_id,
        }
        for key in (
            "chunk_index",
            "total_chunks",
            "start_offset",
            "end_offset",
            "section_path",
            "section_depth",
            "chunker_version",
            "char_count",
            "token_count",
        ):
            if key in chunk:
                attrs[key] = chunk[key]
        graph.add_node(_chunk_node(chunk_id), **attrs)
        chunks_by_doc[doc_id].append(chunk)
        add_edge(
            graph,
            _doc_node(doc_id),
            _chunk_node(chunk_id),
            relation="contains",
            confidence=Confidence.EXTRACTED,
            chunk_index=int(chunk.get("chunk_index", 0)),
        )

    for doc_id, doc_chunks in sorted(chunks_by_doc.items()):
        ordered = sorted(doc_chunks, key=lambda item: (int(item.get("chunk_index", 0)), str(item["chunk_id"])))
        for previous, current in zip(ordered, ordered[1:], strict=False):
            previous_id = _chunk_node(str(previous["chunk_id"]))
            current_id = _chunk_node(str(current["chunk_id"]))
            add_edge(
                graph,
                previous_id,
                current_id,
                relation="next_chunk",
                confidence=Confidence.EXTRACTED,
                provenance={"doc_id": doc_id},
            )
            if previous.get("section_path") and previous.get("section_path") == current.get("section_path"):
                add_edge(
                    graph,
                    previous_id,
                    current_id,
                    relation="same_section",
                    confidence=Confidence.INFERRED,
                    provenance={"doc_id": doc_id, "section_path": previous["section_path"]},
                )

    for source, target, score in sorted(semantic_edges, key=lambda item: (item[0], item[1])):
        add_edge(
            graph,
            _chunk_node(source),
            _chunk_node(target),
            relation="semantic_similar",
            confidence=Confidence.INFERRED,
            score=score,
            provenance={"method": "cosine", "source": "chroma_embeddings"},
        )

    for source, target, score in sorted(lexical_edges, key=lambda item: (item[0], item[1])):
        add_edge(
            graph,
            _chunk_node(source),
            _chunk_node(target),
            relation="lexically_related",
            confidence=Confidence.INFERRED,
            score=score,
            provenance={"method": "binary_token_cosine", "source": "chunk_text"},
        )
    return graph


def project_to_documents(graph: nx.MultiDiGraph) -> nx.Graph:
    """Project the heterogeneous graph into a weighted document graph."""
    projection = nx.Graph()
    document_nodes = [node for node, data in graph.nodes(data=True) if data.get("node_type") == "document"]
    for node in sorted(document_nodes):
        projection.add_node(node, **dict(graph.nodes[node]))

    pair_components: dict[tuple[str, str], dict[str, float]] = defaultdict(
        lambda: {"semantic_weight": 0.0, "lexical_weight": 0.0, "metadata_weight": 0.0}
    )

    def document_for(node: str) -> str | None:
        data = graph.nodes.get(node, {})
        if data.get("node_type") == "document":
            return node
        if data.get("node_type") == "chunk":
            return _doc_node(str(data.get("doc_id", "")))
        return None

    for source, target, data in graph.edges(data=True):
        relation = data.get("relation")
        if relation not in {"semantic_similar", "lexically_related"}:
            continue
        left, right = document_for(str(source)), document_for(str(target))
        if not left or not right or left == right:
            continue
        pair = tuple(sorted((left, right)))
        component = "semantic_weight" if relation == "semantic_similar" else "lexical_weight"
        # Cap each component so long documents cannot dominate solely by
        # producing many near-duplicate chunk pairs.
        pair_components[pair][component] = min(
            5.0,
            pair_components[pair][component] + float(data.get("score", 0.0)),
        )

    facet_to_docs: dict[str, set[str]] = defaultdict(set)
    facet_types: dict[str, str] = {
        str(node): str(data.get("facet_type", ""))
        for node, data in graph.nodes(data=True)
        if data.get("node_type") == "facet"
    }
    for source, target, data in graph.edges(data=True):
        if data.get("relation") not in {"has_route", "has_organisation"}:
            continue
        if graph.nodes.get(target, {}).get("node_type") == "facet":
            facet_to_docs[str(target)].add(str(source))
    for facet, docs in facet_to_docs.items():
        # Route is a parser/routing classification, not a substantive
        # relationship. Never let a small number of route values create
        # document cliques. Metadata may support an already evidenced pair,
        # but does not create projection edges by itself.
        if facet_types.get(facet) == "route":
            continue
        for left, right in combinations(sorted(docs), 2):
            pair = (left, right)
            if pair in pair_components:
                pair_components[pair]["metadata_weight"] += 0.5

    for (left, right), components in sorted(pair_components.items()):
        total = sum(components.values())
        if total <= 0:
            continue
        projection.add_edge(
            left,
            right,
            relation="document_projection",
            confidence=Confidence.INFERRED.value,
            weight=round(total, 6),
            **{key: round(value, 6) for key, value in components.items()},
        )
    return projection
