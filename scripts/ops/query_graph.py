#!/usr/bin/env python3
"""Query the local DfE graph directly and print Markdown responses."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from graph_kb_demo.query import DfeGraphQuery


def _query_and_k(query_parts: list[str], explicit_k: int | None, default_k: int) -> tuple[str, int]:
    raw = " ".join(query_parts).strip()
    if not raw:
        raise RuntimeError("query is required")
    if explicit_k is not None:
        return raw, explicit_k
    words = raw.split()
    if (
        len(words) >= 3
        and words[-3].lower() == "top"
        and words[-2].isdigit()
        and words[-1].lower() == "results"
    ):
        return " ".join(words[:-3]).strip(), int(words[-2])
    if len(words) >= 2 and words[-2].lower() == "top" and words[-1].isdigit():
        return " ".join(words[:-2]).strip(), int(words[-1])
    return raw, default_k


def _call(query: DfeGraphQuery, operation: str, arguments: dict[str, Any]) -> None:
    result = query.execute(operation, arguments)
    if result.get("error"):
        raise RuntimeError(str(result["error"]))
    print(result.get("text", ""))


def _document_arguments(identifier: str, *, include_text: bool, max_chars: int | None) -> dict[str, Any]:
    suffixes = (".pdf", ".doc", ".docx", ".odt", ".rtf", ".md")
    key = "source_file" if identifier.casefold().endswith(suffixes) else "doc_id"
    arguments: dict[str, Any] = {key: identifier, "include_text": include_text}
    if max_chars is not None:
        arguments["max_chars"] = max_chars
    return arguments


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        default=Path(__file__).resolve().parents[2],
        type=Path,
        help="Repository root containing outputs/public_dfe.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    overview = subparsers.add_parser("overview", help="Show network overview.")
    overview.set_defaults(handler=lambda query, args: _call(query, "network_overview", {}))

    token_econ = subparsers.add_parser("token-econ-report", aliases=["ter"], help="Show token economy.")
    token_econ.add_argument("--limit", type=int, default=50)
    token_econ.set_defaults(
        handler=lambda query, args: _call(
            query, "token_econ_report", {"group_by": "operation", "limit": args.limit}
        )
    )

    search_docs = subparsers.add_parser("search-docs", aliases=["sd"], help="Search documents.")
    search_docs.add_argument("query", nargs="+")
    search_docs.add_argument("--k", type=int, default=None)
    search_docs.set_defaults(
        handler=lambda query, args: _call(
            query,
            "corpus_search",
            dict(zip(("query", "k"), _query_and_k(args.query, args.k, 10))),
        )
    )

    search_communities = subparsers.add_parser(
        "search-communities", aliases=["sc"], help="Search communities."
    )
    search_communities.add_argument("query", nargs="+")
    search_communities.add_argument("--k", type=int, default=None)
    search_communities.set_defaults(
        handler=lambda query, args: _call(
            query,
            "community_search",
            dict(zip(("query", "k"), _query_and_k(args.query, args.k, 6))),
        )
    )

    get_community = subparsers.add_parser("get-community", aliases=["gc"], help="Show a community.")
    get_community.add_argument("community_or_source")
    get_community.set_defaults(
        handler=lambda query, args: _call(
            query,
            "community_get",
            ({"community_id": args.community_or_source}
             if args.community_or_source.startswith("community-")
             else {"source_file": args.community_or_source}),
        )
    )

    get_document = subparsers.add_parser("get-document", aliases=["gd"], help="Show a document reference.")
    get_document.add_argument("identifier", help="Exact filename or document ID.")
    get_document.add_argument("--include-text", action="store_true")
    get_document.add_argument("--max-chars", type=int, default=None)
    get_document.set_defaults(
        handler=lambda query, args: _call(
            query,
            "document_get",
            _document_arguments(
                args.identifier,
                include_text=args.include_text,
                max_chars=args.max_chars,
            ),
        )
    )

    related = subparsers.add_parser("related-docs", aliases=["rd"], help="Find related documents.")
    related.add_argument("source_file")
    related.add_argument("--k", type=int, default=5)
    related.set_defaults(
        handler=lambda query, args: _call(
            query,
            "related_documents",
            {"source_file": args.source_file, "k": args.k},
        )
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    query = DfeGraphQuery(args.root.resolve())
    args.handler(query, args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
