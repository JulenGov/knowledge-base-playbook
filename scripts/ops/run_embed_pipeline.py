#!/usr/bin/env python3
# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Run resumable embedding pipeline over parsed markdown."""

from __future__ import annotations

import argparse
from pathlib import Path

from graph_kb_demo.embed.orchestrator import embed_corpus


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run embed pipeline on parsed markdown.")
    parser.add_argument("--parsed-dir", default="outputs/public_dfe/parsed_markdown")
    parser.add_argument("--triage-csv", default="outputs/public_dfe/triage_manifest.csv")
    parser.add_argument("--embeddings-dir", default="outputs/public_dfe/embeddings/chroma")
    parser.add_argument("--embed-manifest", default="outputs/public_dfe/embed_manifest.jsonl")
    parser.add_argument("--chunk-manifest", default="outputs/public_dfe/chunk_manifest.jsonl")
    parser.add_argument("--embed-summary", default="outputs/public_dfe/embed_summary.json")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--max-chars", type=int, default=3000)
    parser.add_argument("--overlap-chars", type=int, default=400)
    parser.add_argument("--batch-size", type=int, default=32)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    result = embed_corpus(
        parsed_dir=Path(args.parsed_dir),
        triage_csv=Path(args.triage_csv),
        embeddings_dir=Path(args.embeddings_dir),
        embed_manifest_path=Path(args.embed_manifest),
        chunk_manifest_path=Path(args.chunk_manifest),
        summary_path=Path(args.embed_summary),
        force=args.force,
        max_chars=args.max_chars,
        overlap_chars=args.overlap_chars,
        batch_size=args.batch_size,
    )
    print(
        f"Embed pipeline complete: scanned={result.n_docs_scanned}, "
        f"embedded={result.n_docs_embedded}, skipped={result.n_docs_skipped}, "
        f"chunks={result.n_chunks_added}, failed={len(result.failed)}"
    )
    return 0 if not result.failed else 2


if __name__ == "__main__":
    raise SystemExit(main())
