# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Typed graph-edge helpers."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

import networkx as nx


class Confidence(StrEnum):
    EXTRACTED = "EXTRACTED"
    INFERRED = "INFERRED"
    AMBIGUOUS = "AMBIGUOUS"


def add_edge(
    graph: nx.MultiDiGraph,
    source: str,
    target: str,
    *,
    relation: str,
    confidence: Confidence,
    score: float | None = None,
    provenance: dict[str, Any] | None = None,
    **attributes: Any,
) -> None:
    payload: dict[str, Any] = {
        "relation": relation,
        "confidence": confidence.value,
        **attributes,
    }
    if score is not None:
        payload["score"] = float(score)
    if provenance:
        payload["provenance"] = dict(provenance)
    graph.add_edge(source, target, **payload)
