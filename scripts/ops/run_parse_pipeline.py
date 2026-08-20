#!/usr/bin/env python3
# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Run reproducible parse pipeline for downloaded public documents."""

from __future__ import annotations

import argparse
from pathlib import Path

from graph_kb_demo.ingest.pipeline import run_parse_pipeline


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run triage+parse pipeline on raw docs.")
    parser.add_argument("--raw-dir", default="inputs/public_dfe/raw", help="Input directory of raw files.")
    parser.add_argument(
        "--parsed-dir",
        default="outputs/public_dfe/parsed_markdown",
        help="Output directory for parsed markdown files.",
    )
    parser.add_argument(
        "--manifest-path",
        default="outputs/public_dfe/parse_manifest.jsonl",
        help="Append-only parse manifest path.",
    )
    parser.add_argument(
        "--triage-csv",
        default="outputs/public_dfe/triage_manifest.csv",
        help="Triage+parse tabular manifest path.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    run_parse_pipeline(
        raw_dir=Path(args.raw_dir),
        outputs_dir=Path(args.parsed_dir),
        manifest_path=Path(args.manifest_path),
        triage_csv_path=Path(args.triage_csv),
    )
    print("Parse pipeline complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
