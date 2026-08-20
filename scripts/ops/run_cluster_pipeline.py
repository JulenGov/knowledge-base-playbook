#!/usr/bin/env python3
# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Detect communities in the weighted document projection."""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from datetime import UTC, datetime
from pathlib import Path

from graph_kb_demo.graph.cluster import detect_communities
from graph_kb_demo.graph.io import load_graph


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--projection", default="outputs/public_dfe/graph/document_projection.json")
    parser.add_argument("--output-dir", default="outputs/public_dfe/cluster")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--resolution", type=float, default=1.0)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    projection_path = Path(args.projection)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    projection = load_graph(projection_path)
    started = time.perf_counter()
    payload = detect_communities(projection, seed=args.seed, resolution=args.resolution)
    payload["runtime_seconds"] = round(time.perf_counter() - started, 6)
    payload["inputs"] = {"projection_sha256": _sha256(projection_path)}
    communities_path = output_dir / "communities.json"
    communities_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    summary = {
        "status": payload["status"],
        "timestamp_utc": datetime.now(tz=UTC).isoformat(),
        "backend": payload["backend"],
        "runtime_seconds": payload["runtime_seconds"],
        "projection_nodes": payload["projection_nodes"],
        "projection_edges": payload["projection_edges"],
        **payload["quality"],
        "parameters": payload["parameters"],
        "inputs": payload["inputs"],
    }
    summary_path = output_dir / "cluster_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")
    with (output_dir / "cluster_manifest.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(summary, sort_keys=True) + "\n")
    print(
        f"Cluster pipeline complete: backend={payload['backend']}, "
        f"communities={payload['quality']['community_count']}, "
        f"modularity={payload['quality']['modularity']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
