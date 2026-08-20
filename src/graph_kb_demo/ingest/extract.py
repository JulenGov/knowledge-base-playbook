# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Docling extraction router adapted for policy-document corpora."""

from __future__ import annotations

from pathlib import Path

from .triage import TriageDecision


def _extract_docling_pdf(path: Path, *, do_ocr: bool, second_pass_tables: bool) -> str:
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import EasyOcrOptions, PdfPipelineOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption

    pipe = PdfPipelineOptions(do_ocr=do_ocr)
    if do_ocr:
        pipe.ocr_options = EasyOcrOptions(lang=["en"])
    if second_pass_tables and hasattr(pipe, "do_table_structure"):
        pipe.do_table_structure = True
    conv = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=pipe)})
    return str(conv.convert(str(path)).document.export_to_markdown())


def _extract_docling_generic(path: Path) -> str:
    from docling.document_converter import DocumentConverter

    conv = DocumentConverter()
    return str(conv.convert(str(path)).document.export_to_markdown())


def extract_document(path: Path, decision: TriageDecision) -> str:
    if decision.route == "pdf_digital_docling":
        return _extract_docling_pdf(path, do_ocr=False, second_pass_tables=decision.second_pass_required)
    if decision.route == "pdf_ocr_docling":
        return _extract_docling_pdf(path, do_ocr=True, second_pass_tables=decision.second_pass_required)
    if decision.route == "office_docling":
        return _extract_docling_generic(path)
    raise ValueError(f"Unsupported triage route: {decision.route}")
