#!/usr/bin/env bash
# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

set -euo pipefail

STAGE="${1:?usage: $0 <stage> [extra args...]}"
shift || true

ROOT_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT_DIR"

PYTHON_BIN="${PYTHON_BIN:-.venv/bin/python}"

if [[ -f ".env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source ".env"
  set +a
fi

case "$STAGE" in
  parse)
    "$PYTHON_BIN" scripts/ops/run_parse_pipeline.py "$@"
    ;;
  watch-parse)
    "$PYTHON_BIN" scripts/ops/watch_parse_pipeline.py "$@"
    ;;
  audit-parse)
    "$PYTHON_BIN" scripts/ops/audit_parse_outputs.py "$@"
    ;;
  embed)
    "$PYTHON_BIN" scripts/ops/run_embed_pipeline.py "$@"
    ;;
  enrich-chunks)
    "$PYTHON_BIN" scripts/ops/enrich_chunk_metadata.py "$@"
    ;;
  graph)
    "$PYTHON_BIN" scripts/ops/run_graph_pipeline.py "$@"
    ;;
  eval-retrieval)
    "$PYTHON_BIN" scripts/ops/eval_retrieval.py "$@"
    ;;
  render-graph)
    "$PYTHON_BIN" scripts/ops/render_graph_projection.py "$@"
    ;;
  render-snapshot)
    "$PYTHON_BIN" scripts/ops/render_graph_snapshot.py "$@"
    ;;
  render-architecture)
    "$PYTHON_BIN" scripts/ops/render_architecture_html.py "$@"
    ;;
  cluster)
    "$PYTHON_BIN" scripts/ops/run_cluster_pipeline.py "$@"
    ;;
  review-communities)
    "$PYTHON_BIN" scripts/ops/review_communities.py "$@"
    ;;
  obsidian|render)
    "$PYTHON_BIN" scripts/ops/export_obsidian_vault.py "$@"
    ;;
  mark-trigger)
    "$PYTHON_BIN" scripts/ops/mark_stage_trigger.py "$@"
    ;;
  *)
    echo "unknown stage '$STAGE'" >&2
    exit 2
    ;;
esac
