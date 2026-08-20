#!/usr/bin/env python3
# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Evaluate dense vs BM25 vs reranked retrieval on embedded chunks."""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
from pathlib import Path

from graph_kb_demo.embed.store import ChromaVectorStore
from graph_kb_demo.retrieve.vector import (
    DEFAULT_RERANKER_MODEL,
    BM25Retriever,
    VectorRetriever,
)

_NOISE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^\s*<</"),
    re.compile(r"^\s*\d+\s+\d+\s+obj\b", re.IGNORECASE),
    re.compile(r"^\s*<\?xml\b", re.IGNORECASE),
    re.compile(r"^\s*/[A-Za-z]"),
    re.compile(r"\bLinearized\b", re.IGNORECASE),
    re.compile(r"\bCatalog\b", re.IGNORECASE),
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run retrieval comparison evaluation.")
    parser.add_argument("--triage-csv", default="outputs/public_dfe/triage_manifest.csv")
    parser.add_argument("--embeddings-dir", default="outputs/public_dfe/embeddings/chroma")
    parser.add_argument("--k", type=int, default=20)
    parser.add_argument("--sample-size", type=int, default=60)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--parsed-dir", default="outputs/public_dfe/parsed_markdown")
    parser.add_argument("--out", default="outputs/public_dfe/eval/retrieval_eval.json")
    parser.add_argument(
        "--rerank-batch-size",
        type=int,
        default=0,
        help="Cross-encoder batch size; 0 evaluates all candidates in one batch.",
    )
    parser.add_argument("--reranker-model", default=DEFAULT_RERANKER_MODEL)
    return parser.parse_args()


def _rank_of_doc(hits: list, doc_id: str) -> int | None:
    for i, hit in enumerate(hits, start=1):
        if getattr(hit, "doc_id", "") == doc_id:
            return i
    return None


def _query_from_parsed_doc(parsed_markdown: Path) -> str:
    text = parsed_markdown.read_text(encoding="utf-8")
    collected_words: list[str] = []
    for line in text.splitlines():
        candidate = line.strip().lstrip("#").strip()
        if len(candidate) < 20:
            continue
        if any(p.search(candidate) for p in _NOISE_PATTERNS):
            continue
        if candidate.lower().startswith(("table", "figure")):
            continue
        words = re.findall(r"[A-Za-z0-9][A-Za-z0-9'/-]*", candidate)
        words = [w for w in words if not re.fullmatch(r"\d+", w)]
        if words:
            collected_words.extend(words)
        if len(words) >= 6:
            return " ".join(words[:14])
    if collected_words:
        return " ".join(collected_words[:14])
    return ""


def main() -> int:
    args = parse_args()
    triage_path = Path(args.triage_csv)
    parsed_dir = Path(args.parsed_dir)
    with triage_path.open(encoding="utf-8", newline="") as f:
        rows = [r for r in csv.DictReader(f) if str(r.get("parse_success", "")).lower() == "true"]
    rows = [r for r in rows if r.get("doc_id")]
    random.Random(args.seed).shuffle(rows)
    rows = rows[: args.sample_size]

    store = ChromaVectorStore(root=Path(args.embeddings_dir))
    dense = VectorRetriever(
        store=store,
        reranker_model=args.reranker_model,
        rerank_batch_size=args.rerank_batch_size or None,
    )
    bm25 = BM25Retriever(store=store)

    dense_hit_at_5 = 0
    dense_hit_at_10 = 0
    dense_hit_at_20 = 0
    dense_hit_at_40 = 0
    bm25_hit_at_5 = 0
    bm25_hit_at_10 = 0
    bm25_hit_at_20 = 0
    bm25_hit_at_40 = 0
    rerank_hit_at_5 = 0
    rerank_hit_at_10 = 0
    rerank_hit_at_20 = 0
    rerank_hit_at_40 = 0
    deltas: list[int] = []
    per_query: list[dict[str, object]] = []

    for row in rows:
        doc_id = str(row["doc_id"])
        parsed_path = parsed_dir / f"{doc_id}.md"
        if not parsed_path.exists():
            continue
        query = _query_from_parsed_doc(parsed_path)
        if not query.strip():
            continue
        d_hits = dense.search(query, k=args.k, rerank=False)
        r_hits = dense.search(query, k=args.k, rerank=True)
        b_hits = bm25.search(query, k=args.k)

        d_rank = _rank_of_doc(d_hits, doc_id)
        r_rank = _rank_of_doc(r_hits, doc_id)
        b_rank = _rank_of_doc(b_hits, doc_id)

        if d_rank is not None and d_rank <= 5:
            dense_hit_at_5 += 1
        if d_rank is not None and d_rank <= 10:
            dense_hit_at_10 += 1
        if d_rank is not None and d_rank <= 20:
            dense_hit_at_20 += 1
        if d_rank is not None and d_rank <= 40:
            dense_hit_at_40 += 1
        if r_rank is not None and r_rank <= 5:
            rerank_hit_at_5 += 1
        if r_rank is not None and r_rank <= 10:
            rerank_hit_at_10 += 1
        if r_rank is not None and r_rank <= 20:
            rerank_hit_at_20 += 1
        if r_rank is not None and r_rank <= 40:
            rerank_hit_at_40 += 1
        if b_rank is not None and b_rank <= 5:
            bm25_hit_at_5 += 1
        if b_rank is not None and b_rank <= 10:
            bm25_hit_at_10 += 1
        if b_rank is not None and b_rank <= 20:
            bm25_hit_at_20 += 1
        if b_rank is not None and b_rank <= 40:
            bm25_hit_at_40 += 1
        if d_rank is not None and r_rank is not None:
            deltas.append(d_rank - r_rank)

        per_query.append(
            {
                "doc_id": doc_id,
                "query": query,
                "dense_rank": d_rank,
                "rerank_rank": r_rank,
                "bm25_rank": b_rank,
            }
        )

    total = len(per_query)
    result = {
        "sample_size": total,
        "k": args.k,
        "dense_hit_rate_at_5": (dense_hit_at_5 / total) if total else 0.0,
        "dense_hit_rate_at_10": (dense_hit_at_10 / total) if total else 0.0,
        "dense_hit_rate_at_20": (dense_hit_at_20 / total) if total else 0.0,
        "dense_hit_rate_at_40": (dense_hit_at_40 / total) if total else 0.0,
        "rerank_hit_rate_at_5": (rerank_hit_at_5 / total) if total else 0.0,
        "rerank_hit_rate_at_10": (rerank_hit_at_10 / total) if total else 0.0,
        "rerank_hit_rate_at_20": (rerank_hit_at_20 / total) if total else 0.0,
        "rerank_hit_rate_at_40": (rerank_hit_at_40 / total) if total else 0.0,
        "bm25_hit_rate_at_5": (bm25_hit_at_5 / total) if total else 0.0,
        "bm25_hit_rate_at_10": (bm25_hit_at_10 / total) if total else 0.0,
        "bm25_hit_rate_at_20": (bm25_hit_at_20 / total) if total else 0.0,
        "bm25_hit_rate_at_40": (bm25_hit_at_40 / total) if total else 0.0,
        "rerank_delta_mean": (sum(deltas) / len(deltas)) if deltas else 0.0,
        "queries": per_query,
    }

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                k: result[k]
                for k in (
                    "sample_size",
                    "k",
                    "dense_hit_rate_at_5",
                    "dense_hit_rate_at_10",
                    "dense_hit_rate_at_20",
                    "dense_hit_rate_at_40",
                    "rerank_hit_rate_at_5",
                    "rerank_hit_rate_at_10",
                    "rerank_hit_rate_at_20",
                    "rerank_hit_rate_at_40",
                    "bm25_hit_rate_at_5",
                    "bm25_hit_rate_at_10",
                    "bm25_hit_rate_at_20",
                    "bm25_hit_rate_at_40",
                    "rerank_delta_mean",
                )
            },
            indent=2,
        )
    )
    print(f"Wrote retrieval eval to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
