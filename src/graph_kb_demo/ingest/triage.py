# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Document triage for mixed public-policy file types."""

from __future__ import annotations

import hashlib
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path

from .metadata import DocumentMetadata

SUPPORTED_EXTENSIONS = {".pdf", ".doc", ".docx", ".odt", ".rtf"}
_DATE_RE = re.compile(r"\b(20\d{2}[-/](?:0[1-9]|1[0-2])[-/](?:0[1-9]|[12]\d|3[01])|20\d{2})\b")
_ORG_HINTS = ("department for education", "education and skills funding agency", "esfa", "ofsted")
_TABLE_HINT_RE = re.compile(r"\b(table|schedule|annex|columns?|rows?)\b", re.IGNORECASE)
_WHITESPACE_COLUMN_RE = re.compile(r".{6,}\s{3,}.{6,}")


@dataclass(frozen=True, slots=True)
class TriageDecision:
    route: str
    reason: str
    second_pass_required: bool
    text_density_hint: float | None
    title_hint: str | None
    published_date_hint: str | None
    organisation_hint: str | None
    has_table_hint: bool


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _safe_text_preview(path: Path, limit_bytes: int = 300_000) -> str:
    raw = path.read_bytes()[:limit_bytes]
    return raw.decode("utf-8", errors="ignore")


def _extract_docx_text_preview(path: Path) -> str:
    with zipfile.ZipFile(path) as zf:
        names = set(zf.namelist())
        chunks: list[str] = []
        for wanted in ("docProps/core.xml", "word/document.xml"):
            if wanted in names:
                chunks.append(zf.read(wanted).decode("utf-8", errors="ignore"))
        return "\n".join(chunks)


def _extract_odt_text_preview(path: Path) -> str:
    with zipfile.ZipFile(path) as zf:
        names = set(zf.namelist())
        chunks: list[str] = []
        for wanted in ("meta.xml", "content.xml"):
            if wanted in names:
                chunks.append(zf.read(wanted).decode("utf-8", errors="ignore"))
        return "\n".join(chunks)


def _title_hint(path: Path, preview: str) -> str | None:
    lines = [line.strip() for line in preview.splitlines() if line.strip()]
    for line in lines[:40]:
        if len(line) < 12:
            continue
        if line.lower().startswith(("http://", "https://")):
            continue
        return line[:220]
    return path.stem.replace("-", " ").replace("_", " ")


def _org_hint(preview: str) -> str | None:
    low = preview.lower()
    for org in _ORG_HINTS:
        if org in low:
            return org
    return None


def _date_hint(preview: str) -> str | None:
    m = _DATE_RE.search(preview)
    return m.group(1) if m else None


def _table_hint(preview: str) -> bool:
    if _TABLE_HINT_RE.search(preview):
        return True
    return any(_WHITESPACE_COLUMN_RE.search(line) for line in preview.splitlines()[:250])


def _pdf_text_density_hint(path: Path) -> float:
    raw = path.read_bytes()
    page_markers = max(raw.count(b"/Type /Page"), 1)
    ascii_count = sum(1 for b in raw[:500_000] if 31 < b < 127)
    return ascii_count / page_markers


def triage_file(path: Path) -> tuple[DocumentMetadata, TriageDecision]:
    ext = path.suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported file extension for triage: {ext}")

    if ext == ".docx":
        preview = _extract_docx_text_preview(path)
    elif ext == ".odt":
        preview = _extract_odt_text_preview(path)
    else:
        preview = _safe_text_preview(path)

    table_hint = _table_hint(preview)
    org = _org_hint(preview)
    date = _date_hint(preview)
    title = _title_hint(path, preview)

    text_density_hint: float | None = None
    if ext == ".pdf":
        text_density_hint = _pdf_text_density_hint(path)
        if text_density_hint >= 2800:
            route = "pdf_digital_docling"
            reason = "pdf has strong embedded-text density"
        else:
            route = "pdf_ocr_docling"
            reason = "pdf has low embedded-text density, prefer OCR path"
    elif ext in {".docx", ".odt", ".rtf", ".doc"}:
        route = "office_docling"
        reason = "office-style policy document route"
    else:
        route = "defer_manual"
        reason = "unsupported route fallback"

    second_pass = table_hint
    decision = TriageDecision(
        route=route,
        reason=reason,
        second_pass_required=second_pass,
        text_density_hint=text_density_hint,
        title_hint=title,
        published_date_hint=date,
        organisation_hint=org,
        has_table_hint=table_hint,
    )
    file_sha256 = _sha256(path)
    doc_id = file_sha256[:16]
    metadata = DocumentMetadata(
        doc_id=doc_id,
        source_path=str(path),
        file_name=path.name,
        extension=ext,
        size_bytes=path.stat().st_size,
        sha256=file_sha256,
        title_hint=title,
        published_date_hint=date,
        organisation_hint=org,
        has_table_hint=table_hint,
        route=route,
        route_reason=reason,
        second_pass_required=second_pass,
        text_density_hint=text_density_hint,
    )
    return metadata, decision
