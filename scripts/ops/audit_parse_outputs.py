#!/usr/bin/env python3
# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path


def main() -> int:
    root = Path(".")
    raw_dir = root / "inputs/public_dfe/raw"
    parsed_dir = root / "outputs/public_dfe/parsed_markdown"
    triage_csv = root / "outputs/public_dfe/triage_manifest.csv"
    summary_json = root / "outputs/public_dfe/parse_summary.json"

    for p in (raw_dir, parsed_dir, triage_csv, summary_json):
        if not p.exists():
            raise SystemExit(f"error: missing {p}")

    raw_files = [p for p in raw_dir.glob("*") if p.is_file()]
    parsed_files = [p for p in parsed_dir.glob("*.md") if p.is_file()]
    parsed_sizes = [p.stat().st_size for p in parsed_files]

    with triage_csv.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))

    failed = [r for r in rows if str(r.get("parse_success", "")).lower() != "true"]
    by_route = Counter(r.get("route", "") for r in rows)
    unique_doc_ids = {r.get("doc_id", "") for r in rows if r.get("doc_id", "")}

    print(f"parse_summary_json={summary_json.read_text(encoding='utf-8').strip()}")
    print(f"raw_files={len(raw_files)}")
    print(f"parsed_files={len(parsed_files)}")
    print(f"triage_rows={len(rows)}")
    print(f"unique_doc_ids={len(unique_doc_ids)}")
    print(f"failed_rows={len(failed)}")
    print(f"min_parsed_bytes={min(parsed_sizes) if parsed_sizes else 0}")
    print(f"max_parsed_bytes={max(parsed_sizes) if parsed_sizes else 0}")
    print(f"parsed_lt_1kb={sum(1 for n in parsed_sizes if n < 1000)}")
    print("routes_breakdown:")
    for route, n in sorted(by_route.items()):
        print(f"{route},{n}")
    print("failed_samples:")
    for row in failed[:10]:
        print(
            ",".join(
                [
                    row.get("file_name", ""),
                    row.get("extension", ""),
                    row.get("route", ""),
                    row.get("parse_error", ""),
                ]
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
