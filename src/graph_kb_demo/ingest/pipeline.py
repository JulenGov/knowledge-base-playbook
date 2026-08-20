# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Reproducible parse pipeline (triage -> extract -> manifests)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from .extract import extract_document
from .manifest import IngestStatus, ManifestEntry, ManifestStore
from .metadata import DocumentMetadata
from .triage import SUPPORTED_EXTENSIONS, triage_file


def _iter_sources(raw_dir: Path) -> list[Path]:
    files = [p for p in sorted(raw_dir.glob("*")) if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS]
    return files


def _write_triage_csv(rows: list[DocumentMetadata], output_csv: Path) -> None:
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    with output_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "doc_id",
                "source_path",
                "file_name",
                "extension",
                "size_bytes",
                "sha256",
                "title_hint",
                "published_date_hint",
                "organisation_hint",
                "has_table_hint",
                "route",
                "route_reason",
                "second_pass_required",
                "text_density_hint",
                "parse_success",
                "parse_error",
                "output_markdown_path",
                "tags",
            ],
        )
        writer.writeheader()
        for row in rows:
            writer.writerow(row.to_dict())


def _already_parsed_doc_ids(manifest: ManifestStore) -> set[str]:
    parsed: set[str] = set()
    for entry in manifest.iter_entries() or []:
        if entry.status is IngestStatus.PARSED:
            parsed.add(entry.doc_id)
    return parsed


def run_parse_pipeline(
    *,
    raw_dir: Path,
    outputs_dir: Path,
    manifest_path: Path,
    triage_csv_path: Path,
) -> None:
    sources = _iter_sources(raw_dir)
    outputs_dir.mkdir(parents=True, exist_ok=True)
    manifest = ManifestStore(manifest_path)
    parsed_doc_ids = _already_parsed_doc_ids(manifest)
    seen_doc_ids: set[str] = set()

    rows: list[DocumentMetadata] = []
    for source in sources:
        metadata, decision = triage_file(source)
        base_doc_id = metadata.doc_id
        if base_doc_id in seen_doc_ids:
            suffix = 2
            while f"{base_doc_id}-dup{suffix}" in seen_doc_ids:
                suffix += 1
            metadata.doc_id = f"{base_doc_id}-dup{suffix}"
        seen_doc_ids.add(metadata.doc_id)
        out_path = outputs_dir / f"{metadata.doc_id}.md"
        if metadata.doc_id in parsed_doc_ids and out_path.exists():
            metadata.parse_success = True
            metadata.output_markdown_path = str(out_path)
            rows.append(metadata)
            continue

        manifest.append(
            ManifestEntry.now(
                doc_id=metadata.doc_id,
                source_path=str(source),
                status=IngestStatus.TRIAGED,
                payload={
                    "route": decision.route,
                    "reason": decision.reason,
                    "second_pass_required": decision.second_pass_required,
                    "has_table_hint": decision.has_table_hint,
                    "text_density_hint": decision.text_density_hint,
                },
            )
        )
        try:
            markdown = extract_document(source, decision)
            out_path.write_text(markdown, encoding="utf-8")
            metadata.parse_success = True
            metadata.output_markdown_path = str(out_path)
            manifest.append(
                ManifestEntry.now(
                    doc_id=metadata.doc_id,
                    source_path=str(source),
                    status=IngestStatus.PARSED,
                    payload={"output_markdown_path": str(out_path), "chars": len(markdown)},
                )
            )
        except (RuntimeError, ValueError, OSError, ImportError) as exc:
            metadata.parse_success = False
            metadata.parse_error = f"{type(exc).__name__}: {exc}"
            manifest.append(
                ManifestEntry.now(
                    doc_id=metadata.doc_id,
                    source_path=str(source),
                    status=IngestStatus.FAILED,
                    payload={"error": metadata.parse_error},
                )
            )
        rows.append(metadata)

    _write_triage_csv(rows, triage_csv_path)
    summary = {
        "total_sources": len(rows),
        "parsed_ok": sum(1 for row in rows if row.parse_success),
        "failed": sum(1 for row in rows if not row.parse_success),
    }
    (outputs_dir.parent / "parse_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
