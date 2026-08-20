#!/usr/bin/env python3
# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Enrich existing Chroma records and write a deterministic chunk manifest."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from graph_kb_demo.embed.chunk import check_coverage, chunk_text
from graph_kb_demo.embed.embed import CHUNKER_VERSION, build_chunk_metadata
from graph_kb_demo.embed.store import ChromaVectorStore


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parsed-dir", default="outputs/public_dfe/parsed_markdown")
    parser.add_argument("--triage-csv", default="outputs/public_dfe/triage_manifest.csv")
    parser.add_argument("--embeddings-dir", default="outputs/public_dfe/embeddings/chroma")
    parser.add_argument("--chunk-manifest", default="outputs/public_dfe/chunk_manifest.jsonl")
    parser.add_argument("--summary", default="outputs/public_dfe/chunk_summary.json")
    parser.add_argument("--max-chars", type=int, default=3000)
    parser.add_argument("--overlap-chars", type=int, default=400)
    return parser.parse_args()


def _load_triage(path: Path) -> dict[str, dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return {
            row["doc_id"]: row
            for row in csv.DictReader(handle)
            if row.get("doc_id")
        }


def main() -> int:
    args = parse_args()
    parsed_dir = Path(args.parsed_dir)
    triage = _load_triage(Path(args.triage_csv))
    store = ChromaVectorStore(root=Path(args.embeddings_dir))
    existing_ids = {chunk_id for chunk_id, _, _ in store.iter_records()}

    manifest_records: list[dict[str, object]] = []
    metadata_ids: list[str] = []
    metadata_values: list[dict[str, object]] = []
    coverage_failures: list[str] = []
    missing_ids: list[str] = []
    docs_scanned = 0
    chunks_planned = 0

    for markdown_path in sorted(parsed_dir.glob("*.md")):
        docs_scanned += 1
        doc_id = markdown_path.stem
        text = markdown_path.read_text(encoding="utf-8")
        chunks = chunk_text(
            text,
            max_chars=args.max_chars,
            overlap_chars=args.overlap_chars,
        )
        coverage = check_coverage(text, chunks)
        if not coverage.passed:
            coverage_failures.append(doc_id)
            continue

        row = triage.get(doc_id, {})
        base_metadata = {
            "file_name": row.get("file_name", ""),
            "source_path": row.get("source_path", ""),
            "route": row.get("route", ""),
            "route_reason": row.get("route_reason", ""),
            "title_hint": row.get("title_hint", ""),
            "published_date_hint": row.get("published_date_hint", ""),
            "organisation_hint": row.get("organisation_hint", ""),
        }
        chunks_planned += len(chunks)
        for chunk in chunks:
            chunk_id = f"{doc_id}::chunk_{chunk.ordinal}"
            metadata = build_chunk_metadata(
                doc_id=doc_id,
                chunk=chunk,
                total_chunks=len(chunks),
                base_metadata=base_metadata,
            )
            manifest_records.append(
                {
                    "chunk_id": chunk_id,
                    "status": "metadata_enriched" if chunk_id in existing_ids else "missing_vector",
                    **metadata,
                }
            )
            if chunk_id in existing_ids:
                metadata_ids.append(chunk_id)
                metadata_values.append(metadata)
            else:
                missing_ids.append(chunk_id)

    store.update_metadata(chunk_ids=metadata_ids, metadatas=metadata_values)
    manifest_path = Path(args.chunk_manifest)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        "".join(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n" for record in manifest_records),
        encoding="utf-8",
    )

    summary = {
        "docs_scanned": docs_scanned,
        "chunks_planned": chunks_planned,
        "chunks_updated": len(metadata_ids),
        "missing_vector_ids": len(missing_ids),
        "coverage_failures": coverage_failures,
        "chunker_version": CHUNKER_VERSION,
        "max_chars": args.max_chars,
        "overlap_chars": args.overlap_chars,
        "vector_store_count": store.count(),
    }
    summary_path = Path(args.summary)
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0 if not coverage_failures and not missing_ids else 2


if __name__ == "__main__":
    raise SystemExit(main())
