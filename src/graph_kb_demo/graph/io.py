# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Versioned JSON persistence for graph artifacts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import networkx as nx


GRAPH_SCHEMA_VERSION = 1


def save_graph(graph: nx.Graph, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {
        "schema_version": GRAPH_SCHEMA_VERSION,
        "graph_type": type(graph).__name__,
        "data": nx.node_link_data(graph, edges="edges"),
    }
    path.write_text(json.dumps(payload, indent=2, sort_keys=True, default=str), encoding="utf-8")


def load_graph(path: Path) -> nx.Graph:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if int(payload.get("schema_version", 0)) != GRAPH_SCHEMA_VERSION:
        raise ValueError("unsupported graph schema version")
    return nx.node_link_graph(
        payload["data"],
        directed=payload.get("graph_type") in {"MultiDiGraph", "DiGraph"},
        multigraph=payload.get("graph_type") in {"MultiDiGraph", "MultiGraph"},
        edges="edges",
    )
