#!/usr/bin/env python3
# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Build the typed corpus graph and weighted document projection."""

from __future__ import annotations

import argparse
from pathlib import Path

from graph_kb_demo.graph.orchestrator import build_graph_corpus


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parsed-dir", default="outputs/public_dfe/parsed_markdown")
    parser.add_argument("--triage-csv", default="outputs/public_dfe/triage_manifest.csv")
    parser.add_argument("--chunk-manifest", default="outputs/public_dfe/chunk_manifest.jsonl")
    parser.add_argument("--embeddings-dir", default="outputs/public_dfe/embeddings/chroma")
    parser.add_argument("--output-dir", default="outputs/public_dfe/graph")
    parser.add_argument("--semantic-k", type=int, default=5)
    parser.add_argument("--semantic-threshold", type=float, default=0.55)
    parser.add_argument("--lexical-k", type=int, default=3)
    parser.add_argument("--lexical-min-score", type=float, default=0.10)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    result = build_graph_corpus(
        parsed_dir=Path(args.parsed_dir),
        triage_csv=Path(args.triage_csv),
        chunk_manifest_path=Path(args.chunk_manifest),
        embeddings_dir=Path(args.embeddings_dir),
        output_dir=Path(args.output_dir),
        semantic_k=args.semantic_k,
        semantic_threshold=args.semantic_threshold,
        lexical_k=args.lexical_k,
        lexical_min_score=args.lexical_min_score,
    )
    print(
        f"Graph pipeline complete: docs={result.docs}, chunks={result.chunks}, "
        f"graph_nodes={result.graph_nodes}, graph_edges={result.graph_edges}, "
        f"projection_nodes={result.projection_nodes}, projection_edges={result.projection_edges}, "
        f"semantic_edges={result.semantic_edges}, lexical_edges={result.lexical_edges}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
