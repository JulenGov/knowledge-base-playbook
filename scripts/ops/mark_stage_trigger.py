#!/usr/bin/env python3
# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Write an explicit marker for the next pipeline stage.

Markers are intentionally passive: they record that an upstream stage has
completed, but do not launch the downstream graph or clustering process.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path


DOWNSTREAM = {
    "embed": "graph",
    "graph": "cluster",
    "cluster": "render",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_stage", choices=sorted(DOWNSTREAM))
    parser.add_argument("--outputs-root", default="outputs/public_dfe")
    parser.add_argument("--summary", help="Optional upstream summary/report path")
    parser.add_argument("--run-id", help="Optional caller-supplied run identifier")
    return parser.parse_args()


def _sha256(path: Path) -> str | None:
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    args = parse_args()
    downstream = DOWNSTREAM[args.source_stage]
    summary_path = Path(args.summary) if args.summary else None
    now = datetime.now(tz=UTC)
    run_id = args.run_id or now.strftime("%Y%m%dT%H%M%SZ")
    payload = {
        "status": "pending",
        "source_stage": args.source_stage,
        "downstream_stage": downstream,
        "run_id": run_id,
        "created_at_utc": now.isoformat(),
        "source_summary": str(summary_path) if summary_path else None,
        "source_summary_sha256": _sha256(summary_path) if summary_path else None,
    }
    trigger_dir = Path(args.outputs_root) / "triggers"
    trigger_dir.mkdir(parents=True, exist_ok=True)
    marker_path = trigger_dir / f"{downstream}.pending.json"
    marker_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"marker": str(marker_path), **payload}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
