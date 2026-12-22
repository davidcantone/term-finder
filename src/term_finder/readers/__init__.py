"""Registry of pluggable document format readers."""

from __future__ import annotations

from pathlib import Path

from .base import FormatReader
from .docx_reader import DocxReader
from .html_reader import HtmlReader
from .markdown_reader import MarkdownReader
from .pdf_reader import PdfReader
from .vtt_reader import VttReader
from .xlsx_reader import XlsxReader

_READERS: list[FormatReader] = [
    PdfReader(),
    DocxReader(),
    XlsxReader(),
    VttReader(),
    MarkdownReader(),
    HtmlReader(),
]


def register_reader(reader: FormatReader) -> None:
    """Register an additional format reader plugin."""
    for idx, existing in enumerate(_READERS):
        if existing.format_id == reader.format_id:
            _READERS[idx] = reader
            return
    _READERS.append(reader)


def available_readers() -> tuple[FormatReader, ...]:
    """Return all registered format readers in display order."""
    return tuple(_READERS)


def available_format_ids() -> tuple[str, ...]:
    """Return the canonical IDs of all registered formats."""
    return tuple(r.format_id for r in _READERS)


def get_reader_by_id(format_id: str) -> FormatReader | None:
    """Look up a reader by its canonical format ID (e.g. 'pdf', 'vtt', 'docx')."""
    key = format_id.lower().strip()
    for reader in _READERS:
        if reader.format_id == key:
            return reader
    return None


def get_reader_for_path(
    path: Path, enabled_formats: tuple[str, ...] | None = None
) -> FormatReader | None:
    """Return the first enabled reader that supports `path`, or None."""
    allowed = (
        {f.lower().strip() for f in enabled_formats}
        if enabled_formats is not None
        else None
    )
    for reader in _READERS:
        if allowed is not None and reader.format_id not in allowed:
            continue
        if reader.matches_path(path):
            return reader
    return None
