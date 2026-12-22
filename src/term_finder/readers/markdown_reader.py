"""Markdown (.md) format reader reporting exact starting line numbers (`line N`)."""

from __future__ import annotations

from pathlib import Path

from ..models import FileError, FileSearchResult, SearchHit, SearchOptions
from ..text_utils import (
    CompiledTerm,
    clean_text_with_line_map,
    decode_text_bytes,
    find_matches_in_clean_text,
)
from .base import FormatReader


class MarkdownReader(FormatReader):
    """Reads Markdown files, preserving multi-line phrase matching and reporting `line N`."""

    format_id = "md"
    display_name = "Markdown (.md)"
    short_label = "MD"
    extensions = (".md", ".markdown")

    def search_file(
        self,
        path: Path,
        rel_path: str,
        compiled_terms: list[CompiledTerm],
        options: SearchOptions,
        *,
        tesseract_path: str | None = None,
        ocr_languages: str = "eng+spa",
    ) -> FileSearchResult:
        result = FileSearchResult(file_rel_path=rel_path, format_label=self.short_label)

        try:
            raw_bytes = path.read_bytes()
        except OSError as exc:
            result.error = FileError(
                file_rel_path=rel_path,
                error_type="Read error",
                detail=str(exc),
            )
            return result

        if not raw_bytes.strip():
            return result

        raw_text = decode_text_bytes(raw_bytes)
        result.units_processed = raw_text.count("\n") + 1
        clean_text, char_lines = clean_text_with_line_map(raw_text)
        if not clean_text:
            return result

        matches = find_matches_in_clean_text(
            clean_text,
            compiled_terms,
            case_sensitive=options.case_sensitive,
            accent_sensitive=options.accent_sensitive,
            snippet_radius=options.snippet_radius,
        )
        for term, clean_start, _clean_end, snippet in matches:
            line_num = char_lines[clean_start] if clean_start < len(char_lines) else 1
            result.hits.append(
                SearchHit(
                    term=term,
                    file_rel_path=rel_path,
                    location=f"line {line_num}",
                    sort_order=line_num,
                    context=snippet,
                    format_label=self.short_label,
                )
            )

        return result
