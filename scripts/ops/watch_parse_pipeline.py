#!/usr/bin/env python3
# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Continuously process new raw files through the parse pipeline."""

from __future__ import annotations

import argparse
from pathlib import Path

from graph_kb_demo.ingest.watch import run_parse_watcher


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Watch raw dir and run resumable parse pipeline.")
    parser.add_argument("--raw-dir", default="inputs/public_dfe/raw")
    parser.add_argument("--parsed-dir", default="outputs/public_dfe/parsed_markdown")
    parser.add_argument("--manifest-path", default="outputs/public_dfe/parse_manifest.jsonl")
    parser.add_argument("--triage-csv", default="outputs/public_dfe/triage_manifest.csv")
    parser.add_argument("--poll-seconds", type=int, default=3600)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    run_parse_watcher(
        raw_dir=Path(args.raw_dir),
        outputs_dir=Path(args.parsed_dir),
        manifest_path=Path(args.manifest_path),
        triage_csv_path=Path(args.triage_csv),
        poll_seconds=args.poll_seconds,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
