# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Read-only query engine for the public DfE graph knowledge base."""

from __future__ import annotations

import json
import html
import logging
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import networkx as nx

from graph_kb_demo.embed.client import DatabricksEmbedClient
from graph_kb_demo.embed.store import ChromaVectorStore
from graph_kb_demo.graph.io import load_graph
from graph_kb_demo.retrieve.vector import VectorRetriever

_TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9'-]{2,}")
_STOPWORDS = frozenset(
    "a an and are as at be but by can could for from has have how in into is it may more of on or that the their this to was were what when which with would".split()
)


def _tokens(text: str) -> list[str]:
    return [token.lower() for token in _TOKEN_RE.findall(text) if token.lower() not in _STOPWORDS]


def _text(value: Any) -> dict[str, Any]:
    """Return a readable response plus the machine-readable payload."""
    if isinstance(value, dict):
        rendered = _render_payload(value)
        return {"text": rendered, "data": value}
    return {"text": str(value)}


def _cell(value: Any) -> str:
    text = html.unescape(str(value if value is not None else ""))
    return text.replace("|", "\\|").replace("\n", " ").strip()


def _link(label: str, path: Any) -> str:
    target = str(path or "").strip()
    return f"[{label}]({target})" if target else "unavailable"


def _render_payload(value: dict[str, Any]) -> str:
    """Render the compact, user-facing form of each query result."""
    if "hits" in value and "query" in value:
        rows = ["| # | File | Title | Community | Score |", "|---:|---|---|---|---:|"]
        for index, hit in enumerate(value.get("hits", []), start=1):
            rows.append(
                f"| {index} | {_link(_cell(hit.get('source_file')), hit.get('source_reference'))} | {_cell(hit.get('title'))} | "
                f"`{_cell(hit.get('community_id'))}` | {_cell(hit.get('score'))} |"
            )
        if len(rows) == 2:
            return f"No documents matched **{_cell(value.get('query'))}**."
        mode = _cell(value.get("retrieval_mode"))
        suffix = f" · `{mode}`" if mode else ""
        return f"### Documents matching “{_cell(value.get('query'))}”{suffix}\n\n" + "\n".join(rows)

    if "communities" in value and "query" in value:
        rows = ["| Community | Matching documents | Score |", "|---|---:|---:|"]
        for item in value.get("communities", []):
            rows.append(
                f"| `{_cell(item.get('community_id'))}` | {_cell(item.get('matching_documents'))} | "
                f"{_cell(item.get('score'))} |"
            )
        if len(rows) == 2:
            return f"No communities matched **{_cell(value.get('query'))}**."
        return f"### Communities matching “{_cell(value.get('query'))}”\n\n" + "\n".join(rows)

    if "records" in value and "totals" in value and "groups" in value:
        totals = value["totals"]
        lines = [
            "### Token economy",
            f"{_cell(value.get('records'))} recorded calls · "
            f"{_cell(totals.get('actual_tokens'))} actual tokens · "
            f"{_cell(totals.get('saved_tokens'))} saved tokens "
            f"({_cell(totals.get('saved_percent'))}% vs counterfactual)",
            "",
            "| Operation | Calls | Actual | Counterfactual | Saved | Saved % |",
            "|---|---:|---:|---:|---:|---:|",
        ]
        for item in value.get("groups", []):
            lines.append(
                f"| `{_cell(item.get('operation'))}` | {_cell(item.get('calls'))} | "
                f"{_cell(item.get('actual_tokens'))} | {_cell(item.get('counterfactual_tokens'))} | "
                f"{_cell(item.get('saved_tokens'))} | {_cell(item.get('saved_percent'))}% |"
            )
        return "\n".join(lines)

    if "graph_nodes" in value and "projection_nodes" in value:
        quality = value.get("communities", {})
        return (
            f"**Network:** {_cell(value.get('graph_nodes'))} nodes / {_cell(value.get('graph_edges'))} edges; "
            f"**projection:** {_cell(value.get('projection_nodes'))} documents / "
            f"{_cell(value.get('projection_edges'))} edges; **communities:** "
            f"{_cell(quality.get('community_count'))} (modularity {_cell(quality.get('modularity'))}); "
            f"**backend:** `{_cell(value.get('backend'))}`."
        )

    if "seed_document" in value and "related_documents" in value:
        seed = value.get("seed_document", {})
        summary = value.get("summary", {})
        lines = [
            f"### Community `{_cell(value.get('community_id'))}`",
            f"Resolved from `{_cell(seed.get('source_file'))}` · {_cell(summary.get('size'))} documents · "
            f"showing the strongest related documents",
            "",
            "| # | File | Title | Relationship weight | Document ID |",
            "|---:|---|---|---:|---|",
        ]
        for index, item in enumerate(value.get("related_documents", []), start=1):
            lines.append(
                f"| {index} | `{_cell(item.get('source_file'))}` | {_cell(item.get('title'))} | "
                f"{_cell(item.get('relationship_weight'))} | `{_cell(item.get('doc_id'))}` |"
            )
        if len(lines) == 4:
            lines.append("| — | No connected documents found in this community | | | |")
        return "\n".join(lines)

    if "members" in value and "community_id" in value:
        summary = value.get("summary", {})
        lines = [
            f"### Community `{_cell(value.get('community_id'))}`",
            f"{_cell(summary.get('size'))} documents · {_cell(summary.get('internal_edges'))} internal edges · "
            f"density {_cell(summary.get('density'))} · backend `{_cell(value.get('backend'))}`.",
            "",
            "| File | Title | Document ID |",
            "|---|---|---|",
        ]
        for member in value.get("members", []):
            lines.append(
                f"| `{_cell(member.get('source_file'))}` | {_cell(member.get('title'))} | "
                f"`{_cell(member.get('doc_id'))}` |"
            )
        return "\n".join(lines)

    if "source_file" in value and "text" in value:
        return (
            f"### {_cell(value.get('source_file'))}\n\n"
            f"**Title:** {_cell(value.get('title'))}  \n"
            f"**Document ID:** `{_cell(value.get('doc_id'))}`  \n"
            f"**Community:** `{_cell(value.get('community_id'))}`  \n"
            f"**Route:** `{_cell(value.get('route'))}`\n\n"
            f"{value.get('text', '')}\n\n"
            f"---\n"
            f"**Parsed Markdown file:** {_link('open parsed Markdown', value.get('parsed_markdown_path'))}  \n"
            f"**Original source document:** {_link('open original source', value.get('source_reference'))}"
        )

    if "source_file" in value and "doc_id" in value:
        return (
            f"### {_cell(value.get('source_file'))}\n\n"
            f"**Title:** {_cell(value.get('title'))}  \n"
            f"**Document ID:** `{_cell(value.get('doc_id'))}`  \n"
            f"**Community:** `{_cell(value.get('community_id'))}`  \n"
            f"**Parsed Markdown:** {_link('open parsed Markdown', value.get('parsed_markdown_path'))}  \n"
            f"**Source document:** {_link('open original source', value.get('source_reference'))}  \n"
            f"**Route:** `{_cell(value.get('route'))}`"
        )

    if "seed_document" in value and "documents" in value:
        seed = value.get("seed_document", {})
        lines = [
            f"### Documents related to `{_cell(seed.get('source_file'))}`",
            f"Community: `{_cell(value.get('community_id'))}` · ranked by weighted graph connection",
            "",
            "| # | File | Title | Relationship weight | Document ID |",
            "|---:|---|---|---:|---|",
        ]
        for index, item in enumerate(value.get("documents", []), start=1):
            lines.append(
                f"| {index} | `{_cell(item.get('source_file'))}` | {_cell(item.get('title'))} | "
                f"{_cell(item.get('relationship_weight'))} | `{_cell(item.get('doc_id'))}` |"
            )
        if len(lines) == 4:
            lines.append("| — | No connected documents found in this community | | | |")
        return "\n".join(lines)

    if "community_path" in value:
        path = " → ".join(f"`{_cell(item)}`" for item in value.get("community_path", []))
        return f"**Document:** `{_cell(value.get('doc_id'))}`  \n**Community path:** {path}"

    if "nodes" in value and "edges" in value:
        return (
            f"**Subgraph:** {_cell(len(value.get('nodes', [])))} nodes / "
            f"{_cell(len(value.get('edges', [])))} edges"
            + (" · truncated" if value.get("truncated") else "")
        )

    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)


def _error(message: str) -> dict[str, Any]:
    return {"error": message}


class DfeGraphQuery:
    """Read-only graph queries with compact Markdown responses."""

    token_econ_method_version = "v2_per_operation_counterfactual"

    def __init__(self, root: Path) -> None:
        self.root = root
        self.graph = load_graph(root / "outputs/public_dfe/graph/graph.json")
        self.projection = load_graph(root / "outputs/public_dfe/graph/document_projection.json")
        self.communities = json.loads(
            (root / "outputs/public_dfe/cluster/communities.json").read_text(encoding="utf-8")
        )
        self.assignments = {
            str(node): str(community)
            for node, community in self.communities.get("assignments", {}).items()
        }
        self.documents = self._load_documents()
        self.doc_ids = sorted(self.documents)
        self.doc_token_estimate = {
            node_id: max(1, len(record["body"]) // 4) for node_id, record in self.documents.items()
        }
        self.total_corpus_token_estimate = sum(self.doc_token_estimate.values())
        self.token_log_path = self.root / "outputs/public_dfe/query/token_log.jsonl"
        self.token_log_path.parent.mkdir(parents=True, exist_ok=True)
        self.corpus = [
            _tokens(f"{record['title']} {record['source_file']} {record['body']}")
            for record in self.documents.values()
        ]
        try:
            from rank_bm25 import BM25Okapi

            self.bm25 = BM25Okapi(self.corpus)
        except ImportError:
            self.bm25 = None
        self.dense_retriever: VectorRetriever | None = None
        self.retrieval_mode = "bm25"
        if all(os.environ.get(name) for name in ("DATABRICKS_HOST", "DATABRICKS_TOKEN", "DATABRICKS_EMBEDDING_ENDPOINT")):
            try:
                self.dense_retriever = VectorRetriever(
                    ChromaVectorStore(root / "outputs/public_dfe/embeddings/chroma"),
                    client=DatabricksEmbedClient(),
                    reranker_model=None,
                )
                self.retrieval_mode = "hybrid_rrf_chroma_bm25"
            except (ImportError, RuntimeError, ValueError):
                logging.getLogger(__name__).warning(
                    "Dense Chroma retrieval unavailable; using BM25 fallback", exc_info=True
                )

    def _load_documents(self) -> dict[str, dict[str, Any]]:
        parsed_dir = self.root / "outputs/public_dfe/parsed_markdown"
        triage: dict[str, dict[str, str]] = {}
        with (self.root / "outputs/public_dfe/triage_manifest.csv").open(
            encoding="utf-8", newline=""
        ) as handle:
            import csv

            for row in csv.DictReader(handle):
                if row.get("doc_id"):
                    triage[str(row["doc_id"])] = row
        records: dict[str, dict[str, Any]] = {}
        for markdown_path in sorted(parsed_dir.glob("*.md")):
            doc_id = markdown_path.stem
            node_id = f"doc::{doc_id}"
            row = triage.get(doc_id, {})
            body = markdown_path.read_text(encoding="utf-8", errors="replace")
            title = next(
                (
                    match.group(1).strip()
                    for line in body.splitlines()
                    if (match := re.match(r"^#{1,6}\s+(.+?)\s*$", line))
                ),
                row.get("file_name", markdown_path.name),
            )
            records[node_id] = {
                "node_id": node_id,
                "doc_id": doc_id,
                "title": title,
                "source_file": row.get("file_name", markdown_path.name),
                "source_path": row.get("source_path", ""),
                "source_reference": str((self.root / row.get("source_path", "")).resolve()) if row.get("source_path") else "",
                "parsed_markdown_path": str(markdown_path.resolve()),
                "route": row.get("route", "unclassified"),
                "body": body,
                "community_id": self.assignments.get(node_id, "unassigned"),
            }
        return records

    def execute(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        handlers = {
            "network_overview": self.network_overview,
            "corpus_search": self.corpus_search,
            "community_search": self.community_search,
            "community_get": self.community_get,
            "community_core_nodes": self.community_core_nodes,
            "document_get": self.document_get,
            "related_documents": self.related_documents,
            "subgraph_extract": self.subgraph_extract,
            "community_hierarchy": self.community_hierarchy,
            "token_econ_report": self.token_econ_report,
        }
        handler = handlers.get(name)
        if handler is None:
            return _error(f"unknown query: {name}")
        result = handler(args)
        self._log_token_econ(name, args, result)
        return result

    def _result_text(self, result: dict[str, Any]) -> str:
        return str(result.get("text", ""))

    def _result_payload(self, result: dict[str, Any]) -> dict[str, Any] | None:
        payload = result.get("data")
        return payload if isinstance(payload, dict) else None

    def _estimate_counterfactual_tokens(self, operation: str, args: dict[str, Any], result: dict[str, Any]) -> int:
        if operation in {"network_overview", "token_econ_report"}:
            return max(1, len(self._result_text(result)) // 4)
        if operation == "corpus_search":
            query = str(args.get("query", "")).strip()
            k = max(1, min(int(args.get("k", 10)), 50))
            ranked = self._rank_documents(query)[:k]
            return max(1, sum(self.doc_token_estimate.get(item["node_id"], 0) for _, item in ranked))
        if operation == "community_search":
            query = str(args.get("query", "")).strip()
            requested_k = max(1, min(int(args.get("k", 6)), 20))
            # Honest fallback: broader corpus_search that still stays query-scoped.
            fallback_k = min(50, max(10, requested_k * 5))
            ranked = self._rank_documents(query)[:fallback_k]
            return max(1, sum(self.doc_token_estimate.get(item["node_id"], 0) for _, item in ranked))
        if operation == "community_get":
            community_id = str(args.get("community_id", "")).strip()
            member_ids = self._members(community_id)
            if not member_ids:
                return max(1, len(self._result_text(result)) // 4)
            return max(1, sum(self.doc_token_estimate.get(node, 0) for node in member_ids))
        if operation == "document_get":
            # No reduction claim: this operation serves the requested document text directly.
            return max(1, len(self._result_text(result)) // 4)
        if operation == "subgraph_extract":
            payload = self._result_payload(result)
            if payload is None:
                try:
                    payload = json.loads(self._result_text(result))
                except json.JSONDecodeError:
                    payload = None
            if payload is None:
                return max(1, len(self._result_text(result)) // 4)
            doc_nodes: set[str] = set()
            for node in payload.get("nodes", []):
                node_id = str(node.get("id", ""))
                if node_id.startswith("doc::"):
                    doc_nodes.add(node_id)
            if not doc_nodes:
                return max(1, len(self._result_text(result)) // 4)
            return max(1, sum(self.doc_token_estimate.get(node_id, 0) for node_id in doc_nodes))
        if operation == "community_hierarchy":
            return max(1, len(self._result_text(result)) // 4)
        return max(1, len(self._result_text(result)) // 4)

    def _log_token_econ(self, operation: str, args: dict[str, Any], result: dict[str, Any]) -> None:
        if operation == "token_econ_report":
            return
        try:
            text = self._result_text(result)
            actual_tokens = max(1, len(text) // 4)
            counterfactual_tokens = self._estimate_counterfactual_tokens(operation, args, result)
            record = {
                "timestamp": datetime.now(UTC).isoformat(),
                "operation": operation,
                "actual_tokens": actual_tokens,
                "counterfactual_tokens": counterfactual_tokens,
                "ratio_vs_counterfactual": round(counterfactual_tokens / actual_tokens, 6),
                "counterfactual_method_version": self.token_econ_method_version,
            }
            with self.token_log_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        except Exception:
            logging.getLogger(__name__).exception("Failed writing token-economy record")

    def token_econ_report(self, args: dict[str, Any]) -> dict[str, Any]:
        group_by = str(args.get("group_by", "operation")).strip() or "operation"
        if group_by != "operation":
            return _error("group_by must be 'operation'")
        limit = max(1, min(int(args.get("limit", 50)), 500))
        method_version = self.token_econ_method_version
        if not self.token_log_path.exists():
            return _text({"records": 0, "group_by": group_by, "groups": []})
        aggregate: dict[str, dict[str, float]] = {}
        records = 0
        with self.token_log_path.open(encoding="utf-8") as handle:
            for line in handle:
                row = json.loads(line)
                if row.get("counterfactual_method_version") != method_version:
                    continue
                operation = str(row.get("operation", "unknown"))
                bucket = aggregate.setdefault(operation, {"calls": 0.0, "actual": 0.0, "counterfactual": 0.0})
                bucket["calls"] += 1
                bucket["actual"] += float(row.get("actual_tokens", 0))
                bucket["counterfactual"] += float(row.get("counterfactual_tokens", 0))
                records += 1
        groups = []
        total_actual = 0.0
        total_counterfactual = 0.0
        for operation, values in aggregate.items():
            actual = max(1.0, values["actual"])
            counterfactual = max(1.0, values["counterfactual"])
            total_actual += values["actual"]
            total_counterfactual += values["counterfactual"]
            groups.append({
                "operation": operation,
                "calls": int(values["calls"]),
                "actual_tokens": int(values["actual"]),
                "counterfactual_tokens": int(values["counterfactual"]),
                "ratio_vs_counterfactual": round(counterfactual / actual, 6),
                "saved_tokens": int(max(0.0, counterfactual - actual)),
                "saved_percent": round(max(0.0, (counterfactual - actual) / counterfactual) * 100.0, 3),
            })
        groups.sort(key=lambda item: item["saved_tokens"], reverse=True)
        total_actual_safe = max(1.0, total_actual)
        total_counterfactual_safe = max(1.0, total_counterfactual)
        totals = {
            "calls": sum(item["calls"] for item in groups),
            "actual_tokens": int(total_actual),
            "counterfactual_tokens": int(total_counterfactual),
            "ratio_vs_counterfactual": round(total_counterfactual_safe / total_actual_safe, 6),
            "saved_tokens": int(max(0.0, total_counterfactual - total_actual)),
            "saved_percent": round(
                max(0.0, (total_counterfactual - total_actual) / total_counterfactual_safe) * 100.0,
                3,
            ),
        }
        return _text(
            {
                "records": records,
                "group_by": group_by,
                "counterfactual_method_version": method_version,
                "totals": totals,
                "groups": groups[:limit],
            }
        )

    def network_overview(self, _args: dict[str, Any]) -> dict[str, Any]:
        return _text({
            "graph_nodes": self.graph.number_of_nodes(),
            "graph_edges": self.graph.number_of_edges(),
            "projection_nodes": self.projection.number_of_nodes(),
            "projection_edges": self.projection.number_of_edges(),
            "documents": len(self.documents),
            "chunks": sum(data.get("node_type") == "chunk" for _, data in self.graph.nodes(data=True)),
            "communities": self.communities.get("quality", {}),
                "backend": self.communities.get("backend"),
            "retrieval_mode": self.retrieval_mode,
        })

    def _rank_lexical_documents(self, query: str) -> list[tuple[float, dict[str, Any]]]:
        terms = _tokens(query)
        if not terms:
            return []
        if self.bm25 is not None:
            scores = self.bm25.get_scores(terms)
        else:
            scores = [sum(term in doc for term in terms) for doc in self.corpus]
        ranked = sorted(
            ((float(score), self.documents[node_id]) for score, node_id in zip(scores, self.doc_ids, strict=True) if score > 0),
            key=lambda item: (-item[0], item[1]["doc_id"]),
        )
        return ranked

    def _rank_documents(self, query: str) -> list[tuple[float, dict[str, Any]]]:
        lexical = self._rank_lexical_documents(query)
        if self.dense_retriever is None:
            return lexical
        try:
            dense_hits = self.dense_retriever.search(query, k=min(50, max(20, len(lexical))), rerank=False)
        except (RuntimeError, ValueError, OSError):
            logging.getLogger(__name__).warning(
                "Dense Chroma query failed; using BM25 fallback", exc_info=True
            )
            return lexical
        dense_by_doc: dict[str, float] = {}
        for hit in dense_hits:
            if hit.doc_id in self.documents:
                dense_by_doc[hit.doc_id] = max(dense_by_doc.get(hit.doc_id, 0.0), float(hit.score))
        if not dense_by_doc:
            return lexical
        lexical_rank = {record["node_id"]: rank for rank, (_, record) in enumerate(lexical, start=1)}
        dense_rank = {
            f"doc::{doc_id}": rank
            for rank, doc_id in enumerate(dense_by_doc, start=1)
        }
        candidates = set(lexical_rank) | set(dense_rank)
        fused: list[tuple[float, dict[str, Any]]] = []
        for node_id in candidates:
            record = self.documents.get(node_id)
            if record is None:
                continue
            score = 0.0
            if node_id in lexical_rank:
                score += 0.5 / (60.0 + lexical_rank[node_id])
            if node_id in dense_rank:
                score += 0.5 / (60.0 + dense_rank[node_id])
            fused.append((score, record))
        fused.sort(key=lambda item: (-item[0], item[1]["doc_id"]))
        return fused

    def corpus_search(self, args: dict[str, Any]) -> dict[str, Any]:
        query = str(args.get("query", "")).strip()
        if not query:
            return _error("query is required")
        k = max(1, min(int(args.get("k", 10)), 50))
        hits = []
        for score, record in self._rank_documents(query)[:k]:
            hits.append({key: record[key] for key in ("doc_id", "node_id", "title", "source_file", "source_path", "source_reference", "route", "community_id")} | {"score": round(score, 6)})
        return _text({"query": query, "retrieval_mode": self.retrieval_mode, "hits": hits})

    def community_search(self, args: dict[str, Any]) -> dict[str, Any]:
        query = str(args.get("query", "")).strip()
        if not query:
            return _error("query is required")
        scores: dict[str, list[float]] = {}
        for score, record in self._rank_documents(query):
            scores.setdefault(str(record["community_id"]), []).append(score)
        ranked = sorted(
            ((max(values), community_id, len(values)) for community_id, values in scores.items()),
            key=lambda item: (-item[0], item[1]),
        )[: max(1, min(int(args.get("k", 6)), 20))]
        return _text({"query": query, "communities": [
            {"community_id": cid, "score": round(score, 6), "matching_documents": count}
            for score, cid, count in ranked
        ]})

    def _members(self, community_id: str) -> list[str]:
        return sorted(node for node, cid in self.assignments.items() if cid == community_id and node in self.documents)

    def _resolve_document(self, args: dict[str, Any]) -> dict[str, Any] | None:
        raw_id = str(args.get("doc_id", "")).strip()
        source_file = str(args.get("source_file", "")).strip()
        title = str(args.get("title", "")).strip()
        node_id = raw_id if raw_id.startswith("doc::") else f"doc::{raw_id}" if raw_id else ""
        record = self.documents.get(node_id) if node_id else None
        if record is None and source_file:
            matches = [item for item in self.documents.values() if item["source_file"] == source_file]
            if len(matches) == 1:
                record = matches[0]
        if record is None and title:
            matches = [item for item in self.documents.values() if item["title"].casefold() == title.casefold()]
            if len(matches) == 1:
                record = matches[0]
        return record

    def community_core_nodes(self, args: dict[str, Any]) -> dict[str, Any]:
        community_id = str(args.get("community_id", "")).strip()
        members = self._members(community_id)
        if not members:
            return _error(f"community not found: {community_id}")
        induced = self.projection.subgraph(members)
        ranked = sorted(induced.degree(weight="weight"), key=lambda item: (-float(item[1]), item[0]))
        k = max(1, min(int(args.get("k", 10)), 50))
        return _text({"community_id": community_id, "nodes": [
            {"doc_id": node.removeprefix("doc::"), "title": self.documents[node]["title"], "weighted_degree": round(float(degree), 6)}
            for node, degree in ranked[:k]
        ]})

    def community_get(self, args: dict[str, Any]) -> dict[str, Any]:
        seed = None
        if args.get("doc_id") or args.get("source_file"):
            seed = self._resolve_document(args)
            if seed is None:
                requested = str(args.get("doc_id") or args.get("source_file") or "").strip()
                return _error(f"seed document not found or ambiguous: {requested}")
        community_id = str(args.get("community_id") or (seed or {}).get("community_id", "")).strip()
        members = self._members(community_id)
        if not members:
            return _error(f"community not found: {community_id}")
        summary = next((item for item in self.communities.get("communities", []) if item.get("community_id") == community_id), {})
        payload = {
            "community_id": community_id,
            "backend": self.communities.get("backend"),
            "quality": self.communities.get("quality", {}),
            "summary": {key: summary.get(key) for key in ("size", "internal_edges", "internal_weight", "density", "route_counts")},
            "members": [{"doc_id": node.removeprefix("doc::"), "title": self.documents[node]["title"], "source_file": self.documents[node]["source_file"]} for node in members],
        }
        if seed is not None:
            payload["seed_document"] = {
                "doc_id": seed["doc_id"],
                "source_file": seed["source_file"],
                "title": seed["title"],
            }
            payload["related_documents"] = self._rank_related_documents(
                seed["node_id"], community_id, int(args.get("k", 5))
            )
        return _text(payload)

    def document_get(self, args: dict[str, Any]) -> dict[str, Any]:
        raw_id = str(args.get("doc_id", "")).strip()
        source_file = str(args.get("source_file", "")).strip()
        title = str(args.get("title", "")).strip()
        record = self._resolve_document(args)
        if record is None:
            requested = raw_id or source_file or title
            return _error(f"document not found or ambiguous: {requested}")
        payload: dict[str, Any] = {
            key: record[key]
            for key in (
                "doc_id", "node_id", "title", "source_file", "source_path", "source_reference",
                "parsed_markdown_path", "route", "community_id"
            )
        }
        if bool(args.get("include_text", False)):
            max_chars = max(500, min(int(args.get("max_chars", 12000)), 30000))
            payload["text"] = record["body"][:max_chars]
        return _text(payload)

    def related_documents(self, args: dict[str, Any]) -> dict[str, Any]:
        seed = self._resolve_document(args)
        if seed is None:
            requested = str(args.get("doc_id") or args.get("source_file") or "").strip()
            return _error(f"seed document not found or ambiguous: {requested}")
        seed_node = str(seed["node_id"])
        community_id = str(args.get("community_id") or seed["community_id"])
        members = set(self._members(community_id))
        if seed_node not in members:
            return _error(f"seed document is not in community: {community_id}")
        k = max(1, min(int(args.get("k", 5)), 50))
        return _text({
            "seed_document": {
                "doc_id": seed["doc_id"],
                "source_file": seed["source_file"],
                "title": seed["title"],
            },
            "community_id": community_id,
            "documents": self._rank_related_documents(seed_node, community_id, k),
        })

    def _rank_related_documents(self, seed_node: str, community_id: str, k: int) -> list[dict[str, Any]]:
        members = set(self._members(community_id))
        k = max(1, min(k, 50))
        ranked: list[tuple[float, str]] = []
        for node in members:
            if node == seed_node:
                continue
            edge_data = self.projection.get_edge_data(seed_node, node)
            if edge_data is None:
                continue
            if self.projection.is_multigraph():
                weight = sum(float(data.get("weight", 1.0)) for data in edge_data.values())
            else:
                weight = float(edge_data.get("weight", 1.0))
            ranked.append((weight, node))
        ranked.sort(key=lambda item: (-item[0], self.documents[item[1]]["source_file"], item[1]))
        return [
                {
                    "doc_id": self.documents[node]["doc_id"],
                    "source_file": self.documents[node]["source_file"],
                    "title": self.documents[node]["title"],
                    "relationship_weight": round(weight, 6),
                }
                for weight, node in ranked[:k]
            ]

    def subgraph_extract(self, args: dict[str, Any]) -> dict[str, Any]:
        seeds = [str(seed) for seed in args.get("seed_nodes", [])]
        if not seeds:
            return _error("seed_nodes must be a non-empty list")
        depth = max(0, min(int(args.get("depth", 1)), 3))
        max_nodes = max(1, min(int(args.get("max_nodes", 200)), 1000))
        visited = {seed for seed in seeds if seed in self.graph}
        frontier = set(visited)
        for _ in range(depth):
            next_frontier: set[str] = set()
            for node in frontier:
                neighbours = self.graph.successors(node) if self.graph.is_directed() else self.graph.neighbors(node)
                next_frontier.update(str(neighbour) for neighbour in neighbours if str(neighbour) not in visited)
            remaining = max_nodes - len(visited)
            if remaining <= 0:
                break
            frontier = set(sorted(next_frontier)[:remaining])
            visited.update(frontier)
        subgraph = self.graph.subgraph(visited)
        return _text({
            "nodes": [{"id": str(node), **{key: data.get(key) for key in ("node_type", "doc_id", "file_name", "route", "community_id") if data.get(key) is not None}} for node, data in subgraph.nodes(data=True)],
            "edges": [{"source": str(source), "target": str(target), **{key: data.get(key) for key in ("relation", "score", "weight", "confidence") if data.get(key) is not None}} for source, target, data in subgraph.edges(data=True)],
            "truncated": len(visited) >= max_nodes,
        })

    def community_hierarchy(self, args: dict[str, Any]) -> dict[str, Any]:
        raw_id = str(args.get("doc_id", "")).strip()
        node_id = raw_id if raw_id.startswith("doc::") else f"doc::{raw_id}"
        if node_id not in self.documents:
            return _error(f"document not found: {raw_id}")
        return _text({"doc_id": node_id.removeprefix("doc::"), "backend": "networkx_louvain", "community_path": [self.assignments.get(node_id, "unassigned")]})
