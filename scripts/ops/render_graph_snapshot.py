#!/usr/bin/env python3
# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Render a static Thermall SVG snapshot of the community-coloured network."""

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path

import networkx as nx

from graph_kb_demo.graph.io import load_graph


COLORS = {
    "bg": "#1a1816",
    "surface": "#383431",
    "panel": "#4a4540",
    "boost": "#5c564f",
    "sage": "#79c39e",
    "rust": "#e77843",
    "apricot": "#ee9b69",
    "cream": "#ead1b5",
    "ochre": "#c98a4a",
    "brick": "#9a3a25",
    "dim_sage": "#5a957a",
}
COMMUNITY_COLORS = [COLORS["sage"], COLORS["rust"], COLORS["apricot"], COLORS["cream"], COLORS["ochre"], COLORS["brick"], COLORS["dim_sage"]]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--projection", default="outputs/public_dfe/graph/document_projection.json")
    parser.add_argument("--communities", default="outputs/public_dfe/cluster/communities.json")
    parser.add_argument("--output", default="assets/dfe_network_communities.svg")
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


def render(graph: nx.Graph, community_payload: dict[str, object]) -> str:
    positions = nx.spring_layout(graph, weight="weight", seed=42, iterations=250)
    assignments = {str(node): str(cid) for node, cid in community_payload.get("assignments", {}).items()}
    communities = sorted(set(assignments.values()))
    colors = {cid: COMMUNITY_COLORS[index % len(COMMUNITY_COLORS)] for index, cid in enumerate(communities)}
    width, height = 1600, 980
    margin_x, margin_y = 110, 100

    def point(node: str) -> tuple[float, float]:
        x, y = positions[node]
        return margin_x + (x + 1) * (width - 2 * margin_x) / 2, margin_y + (y + 1) * (height - 2 * margin_y) / 2

    degree = dict(graph.degree(weight="weight"))
    max_degree = max(degree.values(), default=1.0) or 1.0
    lines: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
        '<title id="title">Public DfE graph communities</title>',
        '<desc id="desc">Community-coloured document projection rendered in the Thermall palette.</desc>',
        f'<rect width="{width}" height="{height}" fill="{COLORS["bg"]}"/>',
        f'<text x="44" y="48" fill="{COLORS["cream"]}" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif" font-size="25" font-weight="600">Public DfE GraphRAG — Louvain communities</text>',
        f'<text x="44" y="75" fill="#b09080" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif" font-size="14">100 documents · 1,013 projection edges · 6 communities · modularity 0.553224</text>',
    ]
    for source, target, data in graph.edges(data=True):
        x1, y1 = point(str(source))
        x2, y2 = point(str(target))
        opacity = min(0.5, 0.10 + float(data.get("weight", 0.0)) * 0.025)
        lines.append(f'<line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" stroke="{COLORS["sage"]}" stroke-opacity="{opacity:.3f}" stroke-width="1.2"/>')
    for node, data in sorted(graph.nodes(data=True)):
        x, y = point(str(node))
        cid = assignments.get(str(node), "unassigned")
        radius = 5 + 12 * (float(degree.get(node, 0.0)) / max_degree) ** 0.5
        lines.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{radius:.2f}" fill="{colors.get(cid, COLORS["panel"])}" stroke="{COLORS["cream"]}" stroke-opacity="0.32" stroke-width="1.2"><title>{html.escape(str(data.get("file_name") or node))} — {html.escape(cid)}</title></circle>')
    legend_x = width - 300
    lines.append(f'<rect x="{legend_x - 20}" y="100" width="260" height="{50 + len(communities) * 28}" rx="8" fill="{COLORS["surface"]}" stroke="{COLORS["boost"]}"/>')
    lines.append(f'<text x="{legend_x}" y="128" fill="{COLORS["sage"]}" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif" font-size="13" font-weight="600">COMMUNITIES</text>')
    for index, cid in enumerate(communities):
        y = 153 + index * 28
        size = next((item.get("size", 0) for item in community_payload.get("communities", []) if item.get("community_id") == cid), 0)
        lines.append(f'<circle cx="{legend_x + 5}" cy="{y - 4}" r="6" fill="{colors[cid]}"/>')
        lines.append(f'<text x="{legend_x + 20}" y="{y}" fill="{COLORS["cream"]}" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif" font-size="12">{html.escape(cid)} · {size} docs</text>')
    lines.append("</svg>")
    return "\n".join(lines) + "\n"


def main() -> int:
    args = parse_args()
    graph = load_graph(Path(args.projection))
    communities = json.loads(Path(args.communities).read_text(encoding="utf-8"))
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(render(graph, communities), encoding="utf-8")
    print(f"Graph snapshot written: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
