# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Community detection for the weighted document projection."""

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime
from typing import Any

import networkx as nx


COMMUNITY_SCHEMA_VERSION = 1


def _community_id(members: set[str], index: int) -> str:
    """Return a stable label based on membership, not Louvain ordering."""
    del members
    return f"community-{index:03d}"


def detect_communities(
    projection: nx.Graph,
    *,
    seed: int = 42,
    resolution: float = 1.0,
) -> dict[str, Any]:
    """Detect weighted communities and return an auditable JSON payload.

    This uses NetworkX's weighted Louvain implementation. NetworkX is already
    part of the graph construction stack and this is the non-copyleft choice
    agreed for the demonstrator; Leiden and graph-tool are not installed or
    invoked by this stage.
    """
    if projection.number_of_nodes() == 0:
        return {
            "schema_version": COMMUNITY_SCHEMA_VERSION,
            "backend": "networkx_louvain",
            "status": "complete",
            "communities": [],
            "assignments": {},
            "quality": {"community_count": 0, "modularity": 0.0},
        }

    communities = list(
        nx.community.louvain_communities(
            projection,
            weight="weight",
            resolution=resolution,
            seed=seed,
        )
    )
    communities.sort(key=lambda members: (min(str(member) for member in members), len(members)))
    assignments: dict[str, str] = {}
    summaries: list[dict[str, Any]] = []
    for index, raw_members in enumerate(communities, start=1):
        members = {str(member) for member in raw_members}
        community_id = _community_id(members, index)
        for member in sorted(members):
            assignments[member] = community_id
        subgraph = projection.subgraph(members)
        route_counts = Counter(
            str(data.get("route") or "unclassified")
            for _, data in subgraph.nodes(data=True)
        )
        internal_weight = sum(
            float(data.get("weight", 1.0))
            for _, _, data in subgraph.edges(data=True)
        )
        summaries.append(
            {
                "community_id": community_id,
                "size": len(members),
                "members": sorted(members),
                "internal_edges": subgraph.number_of_edges(),
                "internal_weight": round(internal_weight, 6),
                "density": round(nx.density(subgraph), 6),
                "route_counts": dict(sorted(route_counts.items())),
            }
        )

    try:
        modularity = nx.community.modularity(projection, communities, weight="weight")
    except ZeroDivisionError:
        modularity = 0.0
    return {
        "schema_version": COMMUNITY_SCHEMA_VERSION,
        "status": "complete",
        "timestamp_utc": datetime.now(tz=UTC).isoformat(),
        "backend": "networkx_louvain",
        "backend_reason": "selected for the demonstrator; NetworkX is already in the graph stack and the alternative Leiden dependency is GPL-licensed",
        "parameters": {"seed": seed, "resolution": resolution, "weight": "weight"},
        "projection_nodes": projection.number_of_nodes(),
        "projection_edges": projection.number_of_edges(),
        "quality": {
            "community_count": len(summaries),
            "modularity": round(float(modularity), 6),
            "largest_community": max((item["size"] for item in summaries), default=0),
            "smallest_community": min((item["size"] for item in summaries), default=0),
        },
        "assignments": dict(sorted(assignments.items())),
        "communities": summaries,
    }
