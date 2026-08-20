# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Export the corpus as an Obsidian-compatible, community-aware vault."""

from __future__ import annotations

import csv
import json
import re
import shutil
from collections import defaultdict
from pathlib import Path
from typing import Any

import networkx as nx

from graph_kb_demo.graph.io import load_graph


THERMALL = {
    "bg": "#1a1816",
    "surface": "#383431",
    "panel": "#4a4540",
    "sage": "#79c39e",
    "rust": "#e77843",
    "apricot": "#ee9b69",
    "cream": "#ead1b5",
    "ochre": "#c98a4a",
    "brick": "#9a3a25",
    "dim_sage": "#5a957a",
}
COMMUNITY_COLORS = (
    THERMALL["sage"],
    THERMALL["rust"],
    THERMALL["apricot"],
    THERMALL["cream"],
    THERMALL["ochre"],
    THERMALL["brick"],
    THERMALL["dim_sage"],
)


def _yaml(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def _title(markdown: str, source_name: str) -> str:
    for line in markdown.splitlines():
        match = re.match(r"^#{1,6}\s+(.+?)\s*$", line)
        if match:
            candidate = re.sub(r"[*_`]", "", match.group(1)).strip()
            if candidate:
                return candidate[:240]
    fallback = Path(source_name).stem
    fallback = re.sub(r"^\d+[-_]", "", fallback)
    return re.sub(r"[-_]+", " ", fallback).strip().title() or "Untitled document"


def _rgb(hex_color: str) -> int:
    color = hex_color.removeprefix("#")
    return (int(color[0:2], 16) << 16) | (int(color[2:4], 16) << 8) | int(color[4:6], 16)


def _graph_config(community_ids: list[str]) -> dict[str, Any]:
    return {
        "collapse-filter": False,
        "search": "",
        "showTags": True,
        "showAttachments": False,
        "hideUnresolved": False,
        "showOrphans": True,
        "collapse-color-groups": False,
        "colorGroups": [
            {
                "query": f"tag:#cluster/{community_id}",
                "color": {"a": 1, "rgb": _rgb(COMMUNITY_COLORS[index % len(COMMUNITY_COLORS)])},
            }
            for index, community_id in enumerate(community_ids)
        ],
        "collapse-display": False,
        "showArrow": True,
        "textFadeMultiplier": 0,
        "nodeSizeMultiplier": 1.26,
        "lineSizeMultiplier": 0.81,
        "collapse-forces": False,
        "centerStrength": 0.42,
        "repelStrength": 12.3,
        "linkStrength": 1,
        "linkDistance": 99,
        "scale": 0.21,
        "close": True,
    }


def export_vault(
    *,
    parsed_dir: Path,
    triage_csv: Path,
    projection_path: Path,
    communities_path: Path,
    output_dir: Path,
    graph_html: Path | None = None,
) -> dict[str, Any]:
    """Write documents, community pages, wikilinks, and Obsidian settings."""
    triage: dict[str, dict[str, str]] = {}
    with triage_csv.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row.get("doc_id"):
                triage[str(row["doc_id"])] = row

    communities = json.loads(communities_path.read_text(encoding="utf-8"))
    assignments: dict[str, str] = {
        str(node_id): str(community_id)
        for node_id, community_id in communities.get("assignments", {}).items()
    }
    projection = load_graph(projection_path)
    documents: dict[str, dict[str, Any]] = {}
    for markdown_path in sorted(parsed_dir.glob("*.md")):
        doc_id = markdown_path.stem
        node_id = f"doc::{doc_id}"
        row = triage.get(doc_id, {})
        body = markdown_path.read_text(encoding="utf-8", errors="replace")
        documents[node_id] = {
            "doc_id": doc_id,
            "node_id": node_id,
            "title": _title(body, row.get("file_name", markdown_path.name)),
            "source_file": row.get("file_name", markdown_path.name),
            "source_path": row.get("source_path", ""),
            "route": row.get("route", "unclassified"),
            "organisation": row.get("organisation_hint", ""),
            "published_date": row.get("published_date_hint", ""),
            "body": body,
        }

    doc_paths = {node_id: Path("Documents") / f"{data['doc_id']}.md" for node_id, data in documents.items()}
    community_members: dict[str, list[str]] = defaultdict(list)
    for node_id, community_id in assignments.items():
        if node_id in documents:
            community_members[community_id].append(node_id)
    community_members = {key: sorted(value) for key, value in sorted(community_members.items())}

    documents_dir = output_dir / "Documents"
    communities_dir = output_dir / "Communities"
    documents_dir.mkdir(parents=True, exist_ok=True)
    communities_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / ".obsidian").mkdir(parents=True, exist_ok=True)

    def link(node_id: str) -> str:
        return f"[[{doc_paths[node_id].with_suffix('')}]]"

    def community_link(community_id: str) -> str:
        return f"[[Communities/Community {community_id.removeprefix('community-')}]]"

    for node_id, data in sorted(documents.items()):
        community_id = assignments.get(node_id, "unassigned")
        related: list[tuple[float, str]] = []
        if node_id in projection:
            for neighbour in projection.neighbors(node_id):
                if neighbour in documents:
                    related.append((float(projection[node_id][neighbour].get("weight", 0.0)), str(neighbour)))
        related.sort(key=lambda item: (-item[0], item[1]))
        tags = ["dfe", f"cluster/{community_id}"]
        frontmatter = [
            "---",
            f"id: {_yaml(node_id)}",
            f"doc_id: {_yaml(data['doc_id'])}",
            f"title: {_yaml(data['title'])}",
            f"source_file: {_yaml(data['source_file'])}",
            f"source_path: {_yaml(data['source_path'])}",
            f"route: {_yaml(data['route'])}",
            f"organisation: {_yaml(data['organisation'])}",
            f"published_date: {_yaml(data['published_date'])}",
            f"community_id: {_yaml(community_id)}",
            f"tags: {_yaml(tags)}",
            "---",
        ]
        related_lines = [
            f"- {link(neighbour)} — weight `{weight:.3f}`"
            for weight, neighbour in related[:25]
        ] or ["- No projection neighbours"]
        content = "\n".join(
            frontmatter
            + [
                "",
                f"# {data['title']}",
                "",
                f"**Community:** {community_link(community_id)}  ",
                f"**Route:** `{data['route']}`  ",
                f"**Source:** `{data['source_file']}`",
                "",
                "## Related documents",
                "",
                *related_lines,
                "",
                "## Extracted source",
                "",
                data["body"].rstrip(),
                "",
            ]
        )
        (output_dir / doc_paths[node_id]).write_text(content, encoding="utf-8")

    community_summary = {item["community_id"]: item for item in communities.get("communities", [])}
    for community_id, members in community_members.items():
        summary = community_summary.get(community_id, {})
        member_lines = [f"- {link(node_id)} — {documents[node_id]['title']}" for node_id in members]
        content = "\n".join(
            [
                "---",
                f"id: {_yaml(community_id)}",
                "type: community",
                f"community_id: {_yaml(community_id)}",
                f"backend: {_yaml(communities.get('backend', 'networkx_louvain'))}",
                f"tags: {_yaml(['dfe', 'community', f'community/{community_id}'])}",
                "---",
                "",
                f"# Community {community_id.removeprefix('community-')}",
                "",
                f"**Members:** {len(members)}  ",
                f"**Modularity:** `{communities.get('quality', {}).get('modularity', 0.0)}`  ",
                f"**Internal weight:** `{summary.get('internal_weight', 0.0)}`",
                "",
                "## Members",
                "",
                *member_lines,
                "",
                "This community is a graph-derived grouping, not a human-validated topic label.",
                "",
            ]
        )
        (communities_dir / f"Community {community_id.removeprefix('community-')}.md").write_text(
            content,
            encoding="utf-8",
        )

    community_links = [
        f"- {community_link(community_id)} — {len(members)} documents"
        for community_id, members in community_members.items()
    ]
    (output_dir / "index.md").write_text(
        "\n".join(
            [
                "# Public DfE GraphRAG",
                "",
                "Obsidian vault exported from the parsed, embedded, and Louvain-clustered corpus.",
                "",
                f"- Documents: {len(documents)}",
                f"- Communities: {len(community_members)}",
                f"- Backend: `{communities.get('backend', 'networkx_louvain')}`",
                "",
                "## Communities",
                "",
                *community_links,
                "",
                "## Navigation",
                "",
                "- [[Dashboard]]",
                "- [[Graph Projection]]",
                "",
            ]
        ),
        encoding="utf-8",
    )
    (output_dir / "Dashboard.md").write_text(
        "\n".join(
            [
                "# Dashboard",
                "",
                "Use the native Obsidian graph view to inspect document links and community colours.",
                "",
                "## Community backend",
                "",
                f"`{communities.get('backend', 'networkx_louvain')}` — modularity `{communities.get('quality', {}).get('modularity', 0.0)}`.",
                "",
                "## Notes",
                "",
                "- Document notes are under `Documents/`.",
                "- Community pages are under `Communities/`.",
                "- Community membership is recorded in frontmatter as `community_id` and `cluster/<id>`.",
                "- Community assignments are a demo baseline and require human validation before substantive claims.",
                "",
            ]
        ),
        encoding="utf-8",
    )
    (output_dir / "Graph Projection.md").write_text(
        "\n".join(
            [
                "# Graph Projection",
                "",
                "The standalone HTML projection is included in this vault as `Graph Projection.html`.",
                "Open it from the vault file browser for the interactive Thermall canvas view.",
                "",
            ]
        ),
        encoding="utf-8",
    )
    (output_dir / ".obsidian" / "graph.json").write_text(
        json.dumps(_graph_config(sorted(community_members)), indent=2),
        encoding="utf-8",
    )
    if graph_html and graph_html.is_file():
        shutil.copyfile(graph_html, output_dir / "Graph Projection.html")

    manifest = {
        "status": "complete",
        "documents": len(documents),
        "communities": len(community_members),
        "backend": communities.get("backend", "networkx_louvain"),
        "output_dir": str(output_dir),
        "community_ids": sorted(community_members),
    }
    (output_dir / "vault_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest
