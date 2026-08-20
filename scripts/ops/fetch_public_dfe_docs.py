#!/usr/bin/env python3
# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Fetch public DfE/GOV.UK document files and save a local manifest + raw files."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
import time
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin, urlparse
from urllib.request import Request, urlopen

DEFAULT_QUERY = "apprenticeships skills funding"
SEARCH_BASE = "https://www.gov.uk/api/search.json"
USER_AGENT = "public-dfe-graphrag-demo/0.1"
ALLOWED_EXTENSIONS = (".pdf", ".doc", ".docx", ".odt", ".rtf")


def _slugify(value: str) -> str:
    value = value.strip().lower()
    value = re.sub(r"[^a-z0-9]+", "-", value)
    return value.strip("-")[:80] or "untitled"


def _fetch_json(url: str, timeout: int = 30) -> dict[str, Any]:
    req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _fetch_bytes(url: str, timeout: int = 60) -> bytes:
    req = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _fetch_text(url: str, timeout: int = 60) -> str:
    req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
    with urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def build_search_url(query: str, count: int, start: int) -> str:
    params = {
        "q": query,
        "count": str(count),
        "start": str(start),
        "filter_organisations[]": "department-for-education",
    }
    return f"{SEARCH_BASE}?{urlencode(params, doseq=True)}"


def search_documents(query: str, limit: int, batch_size: int) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    start = 0

    while len(items) < limit:
        remaining = limit - len(items)
        count = min(batch_size, remaining)
        url = build_search_url(query=query, count=count, start=start)
        payload = _fetch_json(url)
        batch = payload.get("results", [])
        if not batch:
            break
        items.extend(batch)
        start += len(batch)
        if len(batch) < count:
            break

    return items[:limit]


def normalise_result(item: dict[str, Any]) -> dict[str, str]:
    title = str(item.get("title") or "").strip() or "Untitled"
    link = str(item.get("link") or "").strip()
    if link and link.startswith("/"):
        link = f"https://www.gov.uk{link}"
    description = str(item.get("description") or "").strip()
    public_timestamp = str(item.get("public_timestamp") or "")
    document_type = str(item.get("format") or item.get("content_store_document_type") or "")
    return {
        "title": title,
        "url": link,
        "description": description,
        "public_timestamp": public_timestamp,
        "document_type": document_type,
        "source": "gov.uk",
    }


def _is_allowed_file_url(url: str) -> bool:
    parsed = urlparse(url)
    path = parsed.path.lower()
    return path.endswith(ALLOWED_EXTENSIONS)


def _extract_document_urls(page_url: str) -> list[str]:
    try:
        html = _fetch_text(page_url)
    except (HTTPError, URLError, TimeoutError):
        return []

    hrefs = re.findall(r'href=["\']([^"\']+)["\']', html, flags=re.IGNORECASE)
    out: list[str] = []
    seen: set[str] = set()
    for href in hrefs:
        absolute = urljoin(page_url, href.strip())
        if _is_allowed_file_url(absolute) and absolute not in seen:
            seen.add(absolute)
            out.append(absolute)
    return out


def expand_to_document_files(rows: list[dict[str, str]], limit: int) -> list[dict[str, str]]:
    expanded: list[dict[str, str]] = []
    seen_files: set[str] = set()

    for row in rows:
        if len(expanded) >= limit:
            break
        page_url = row["url"]
        if not page_url:
            continue

        candidate_urls: list[str] = []
        if _is_allowed_file_url(page_url):
            candidate_urls.append(page_url)
        candidate_urls.extend(_extract_document_urls(page_url))

        for file_url in candidate_urls:
            if file_url in seen_files:
                continue
            seen_files.add(file_url)
            item = dict(row)
            item["url"] = file_url
            item["source_page_url"] = page_url
            expanded.append(item)
            if len(expanded) >= limit:
                break

        time.sleep(0.1)

    return expanded


def write_manifest(rows: list[dict[str, str]], output_csv: Path) -> None:
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    with output_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "title",
                "url",
                "description",
                "public_timestamp",
                "document_type",
                "source",
                "source_page_url",
                "downloaded",
                "local_path",
                "sha256",
                "error",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)


def download_rows(rows: list[dict[str, str]], output_dir: Path, pause: float) -> list[dict[str, str]]:
    output_dir.mkdir(parents=True, exist_ok=True)
    enriched: list[dict[str, str]] = []
    for idx, row in enumerate(rows, start=1):
        url = row["url"]
        item = dict(row)
        item["downloaded"] = "false"
        item["local_path"] = ""
        item["sha256"] = ""
        item["error"] = ""

        if not url:
            item["error"] = "missing_url"
            enriched.append(item)
            continue

        slug = _slugify(row["title"])
        parsed = urlparse(url)
        ext = Path(parsed.path).suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            ext = ".bin"
        file_path = output_dir / f"{idx:03d}-{slug}{ext}"

        try:
            data = _fetch_bytes(url)
            file_path.write_bytes(data)
            item["downloaded"] = "true"
            item["local_path"] = str(file_path)
            item["sha256"] = hashlib.sha256(data).hexdigest()
        except (HTTPError, URLError, TimeoutError) as exc:
            item["error"] = f"{type(exc).__name__}: {exc}"

        enriched.append(item)
        if pause > 0:
            time.sleep(pause)

    return enriched


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fetch public DfE document files from GOV.UK.")
    parser.add_argument("--query", default=DEFAULT_QUERY, help="Search query.")
    parser.add_argument("--limit", type=int, default=100, help="How many documents to collect.")
    parser.add_argument("--batch-size", type=int, default=50, help="API page size.")
    parser.add_argument(
        "--manifest",
        default="inputs/public_dfe/manifest.csv",
        help="Where to write CSV manifest.",
    )
    parser.add_argument(
        "--raw-dir",
        default="inputs/public_dfe/raw",
        help="Where to store downloaded raw files.",
    )
    parser.add_argument("--list-only", action="store_true", help="Only produce manifest; skip downloads.")
    parser.add_argument("--pause-seconds", type=float, default=0.2, help="Pause between downloads.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        results = search_documents(query=args.query, limit=args.limit, batch_size=args.batch_size)
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError, ValueError) as exc:
        print(f"Failed to query GOV.UK search API: {exc}", file=sys.stderr)
        return 1

    rows = [normalise_result(item) for item in results]
    rows = expand_to_document_files(rows, limit=args.limit)
    if not rows:
        print("No document file links found for the provided query and limit.", file=sys.stderr)
        return 1
    if args.list_only:
        enriched = []
        for row in rows:
            item = dict(row)
            item.update(
                {
                    "source_page_url": item.get("source_page_url", ""),
                    "downloaded": "false",
                    "local_path": "",
                    "sha256": "",
                    "error": "",
                }
            )
            enriched.append(item)
    else:
        enriched = download_rows(rows, Path(args.raw_dir), pause=args.pause_seconds)

    write_manifest(enriched, Path(args.manifest))
    print(f"Wrote {len(enriched)} entries to {args.manifest}")
    if not args.list_only:
        ok_count = sum(1 for row in enriched if row["downloaded"] == "true")
        print(f"Downloaded {ok_count}/{len(enriched)} files to {args.raw_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
