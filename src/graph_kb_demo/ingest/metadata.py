# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Metadata schema for document extraction and graph classification."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(slots=True)
class DocumentMetadata:
    doc_id: str
    source_path: str
    file_name: str
    extension: str
    size_bytes: int
    sha256: str
    title_hint: str | None = None
    published_date_hint: str | None = None
    organisation_hint: str | None = None
    has_table_hint: bool = False
    route: str = ""
    route_reason: str = ""
    second_pass_required: bool = False
    text_density_hint: float | None = None
    parse_success: bool = False
    parse_error: str | None = None
    output_markdown_path: str | None = None
    tags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
