# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Watch loop for resumable parse processing of newly landed files."""

from __future__ import annotations

import time
from pathlib import Path

from .pipeline import run_parse_pipeline


def run_parse_watcher(
    *,
    raw_dir: Path,
    outputs_dir: Path,
    manifest_path: Path,
    triage_csv_path: Path,
    poll_seconds: int,
) -> None:
    if poll_seconds < 1:
        raise ValueError("poll_seconds must be >= 1")

    print(f"[watch] watching {raw_dir} every {poll_seconds}s")
    while True:
        run_parse_pipeline(
            raw_dir=raw_dir,
            outputs_dir=outputs_dir,
            manifest_path=manifest_path,
            triage_csv_path=triage_csv_path,
        )
        print("[watch] cycle complete")
        time.sleep(poll_seconds)
