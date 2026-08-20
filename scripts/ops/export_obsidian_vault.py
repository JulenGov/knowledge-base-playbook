#!/usr/bin/env python3
# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Export the clustered public DfE corpus as an Obsidian vault."""

from __future__ import annotations

import argparse
from pathlib import Path

from graph_kb_demo.render.obsidian import export_vault


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parsed-dir", default="outputs/public_dfe/parsed_markdown")
    parser.add_argument("--triage-csv", default="outputs/public_dfe/triage_manifest.csv")
    parser.add_argument("--projection", default="outputs/public_dfe/graph/document_projection.json")
    parser.add_argument("--communities", default="outputs/public_dfe/cluster/communities.json")
    parser.add_argument("--graph-html", default="outputs/public_dfe/graph/document_projection.html")
    parser.add_argument("--output-dir", default="outputs/public_dfe/obsidian_vault")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    result = export_vault(
        parsed_dir=Path(args.parsed_dir),
        triage_csv=Path(args.triage_csv),
        projection_path=Path(args.projection),
        communities_path=Path(args.communities),
        output_dir=Path(args.output_dir),
        graph_html=Path(args.graph_html),
    )
    print(
        f"Obsidian vault written: {result['output_dir']} "
        f"({result['documents']} documents, {result['communities']} communities, "
        f"backend={result['backend']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
