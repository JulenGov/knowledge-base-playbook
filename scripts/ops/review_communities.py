#!/usr/bin/env python3
# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Create a human-review worksheet for graph-derived community labels."""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import networkx as nx

from graph_kb_demo.graph.io import load_graph

_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z'-]{3,}")
_STOPWORDS = frozenset(
    "about after again also been being between could document documents each from have into more other should than their these those through under using which with would".split()
)


def _tokens(text: str) -> list[str]:
    return [token.lower() for token in _TOKEN_RE.findall(text) if token.lower() not in _STOPWORDS]


def _title(markdown: str, fallback: str) -> str:
    for line in markdown.splitlines():
        match = re.match(r"^#{1,6}\s+(.+?)\s*$", line)
        if match:
            return match.group(1).strip()[:240]
    return fallback


def build_review(
    *,
    parsed_dir: Path,
    triage_csv: Path,
    projection_path: Path,
    communities_path: Path,
    top_n: int = 5,
) -> dict[str, Any]:
    triage: dict[str, dict[str, str]] = {}
    with triage_csv.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row.get("doc_id"):
                triage[str(row["doc_id"])] = row

    community_payload = json.loads(communities_path.read_text(encoding="utf-8"))
    projection = load_graph(projection_path)
    documents: dict[str, dict[str, Any]] = {}
    for markdown_path in sorted(parsed_dir.glob("*.md")):
        doc_id = markdown_path.stem
        body = markdown_path.read_text(encoding="utf-8", errors="replace")
        row = triage.get(doc_id, {})
        node_id = f"doc::{doc_id}"
        documents[node_id] = {
            "doc_id": doc_id,
            "title": _title(body, row.get("file_name", markdown_path.name)),
            "source_file": row.get("file_name", markdown_path.name),
            "route": row.get("route", "unclassified"),
            "body": body,
        }

    assignments = {str(node): str(cid) for node, cid in community_payload.get("assignments", {}).items()}
    members: dict[str, list[str]] = defaultdict(list)
    for node_id, community_id in assignments.items():
        if node_id in documents:
            members[community_id].append(node_id)

    reviews: list[dict[str, Any]] = []
    for community_id, community_members in sorted(members.items()):
        member_set = set(community_members)
        induced = projection.subgraph(member_set)
        central = sorted(induced.degree(weight="weight"), key=lambda item: (-float(item[1]), item[0]))[:top_n]
        term_counts = Counter(
            token
            for node_id in community_members
            for token in _tokens(f"{documents[node_id]['title']} {documents[node_id]['body']}")
        )
        externality: list[tuple[float, str]] = []
        for node_id in community_members:
            total = float(projection.degree(node_id, weight="weight"))
            internal = float(induced.degree(node_id, weight="weight"))
            externality.append((total - internal, node_id))
        boundary = sorted(externality, key=lambda item: (-item[0], item[1]))[:top_n]
        reviews.append(
            {
                "community_id": community_id,
                "size": len(community_members),
                "suggested_terms": [term for term, _ in term_counts.most_common(12)],
                "representatives": [
                    {"doc_id": node_id.removeprefix("doc::"), "title": documents[node_id]["title"], "weighted_degree": round(float(degree), 6)}
                    for node_id, degree in central
                ],
                "boundary_documents": [
                    {"doc_id": node_id.removeprefix("doc::"), "title": documents[node_id]["title"], "external_weight": round(float(weight), 6)}
                    for weight, node_id in boundary
                    if weight > 0
                ],
                "review": {
                    "label": "",
                    "status": "unreviewed",
                    "coherent": None,
                    "action": "review",
                    "notes": "",
                    "reviewed_by": "",
                    "reviewed_at": "",
                },
            }
        )
    return {
        "status": "review_required",
        "backend": community_payload.get("backend"),
        "modularity": community_payload.get("quality", {}).get("modularity"),
        "instructions": [
            "Read the representative documents for each community.",
            "Check the suggested terms against the extracted text, not just filenames.",
            "Inspect boundary documents for likely misassignments or mixed topics.",
            "Set review.status to reviewed, coherent to true/false, and record a human label and notes.",
            "Do not treat a graph-derived label as a substantive topic claim until reviewed.",
        ],
        "communities": reviews,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parsed-dir", default="outputs/public_dfe/parsed_markdown")
    parser.add_argument("--triage-csv", default="outputs/public_dfe/triage_manifest.csv")
    parser.add_argument("--projection", default="outputs/public_dfe/graph/document_projection.json")
    parser.add_argument("--communities", default="outputs/public_dfe/cluster/communities.json")
    parser.add_argument("--output-dir", default="outputs/public_dfe/cluster")
    args = parser.parse_args()
    payload = build_review(
        parsed_dir=Path(args.parsed_dir),
        triage_csv=Path(args.triage_csv),
        projection_path=Path(args.projection),
        communities_path=Path(args.communities),
    )
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "community_review.json"
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    lines = [
        "# Community label review",
        "",
        "This is a human-validation worksheet. The current Louvain assignments are graph-derived and the proposed terms are only evidence for review.",
        "",
        f"Backend: `{payload['backend']}`  ",
        f"Modularity: `{payload['modularity']}`",
        "",
        "## Review procedure",
        "",
        *[f"1. {instruction}" for instruction in payload["instructions"]],
    ]
    for community in payload["communities"]:
        lines.extend(
            [
                "",
                f"## {community['community_id']} ({community['size']} documents)",
                "",
                f"Suggested terms: {', '.join(f'`{term}`' for term in community['suggested_terms'])}",
                "",
                "### Representatives",
                "",
                *[f"- `{item['doc_id']}` — {item['title']} (weighted degree `{item['weighted_degree']}`)" for item in community["representatives"]],
                "",
                "### Boundary documents",
                "",
                *([f"- `{item['doc_id']}` — {item['title']} (external weight `{item['external_weight']}`)" for item in community["boundary_documents"]] or ["- None identified"]),
                "",
                "### Human decision",
                "",
                "- Label:  ",
                "- Status: `unreviewed`  ",
                "- Coherent:  ",
                "- Action: `review`  ",
                "- Notes: ",
            ]
        )
    md_path = output_dir / "community_review.md"
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Community review written: {md_path} and {json_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
