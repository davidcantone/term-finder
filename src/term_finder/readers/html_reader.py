"""HTML (.htm / .html) format reader extracting visible text only with exact source line tracking."""

from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path

from ..models import FileError, FileSearchResult, SearchHit, SearchOptions
from ..text_utils import (
    CompiledTerm,
    decode_text_bytes,
    find_matches_in_clean_text,
)
from .base import FormatReader

_META_CHARSET_RE = re.compile(
    rb"""<meta[^>]+charset\s*=\s*["']?\s*([A-Za-z0-9._-]+)""",
    re.IGNORECASE,
)
_SKIP_TAGS = frozenset({"script", "style", "noscript", "template", "head", "svg"})
_BLOCK_TAGS = frozenset(
    {
        "p",
        "div",
        "br",
        "li",
        "ul",
        "ol",
        "tr",
        "td",
        "th",
        "table",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "section",
        "article",
        "header",
        "footer",
        "nav",
        "main",
        "aside",
        "blockquote",
        "pre",
        "dt",
        "dd",
        "hr",
    }
)


def _sniff_html_charset(raw_bytes: bytes) -> str | None:
    """Inspect the first 4 KiB of an HTML document for a `<meta charset=...>` declaration."""
    head_bytes = raw_bytes[:4096]
    match = _META_CHARSET_RE.search(head_bytes)
    if match:
        return match.group(1).decode("ascii", errors="ignore").strip()
    return None


class _VisibleTextExtractor(HTMLParser):
    """Extracts visible body text from HTML while recording each character's source line."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._chars: list[str] = []
        self._lines: list[int] = []
        self._pending_space = False
        self._pending_space_line = 1

    def _request_space(self, line: int) -> None:
        if self._chars and not self._pending_space:
            self._pending_space = True
            self._pending_space_line = line

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_l = tag.lower()
        if tag_l in _SKIP_TAGS:
            self._skip_depth += 1
        elif self._skip_depth == 0 and tag_l in _BLOCK_TAGS:
            self._request_space(self.getpos()[0])

    def handle_endtag(self, tag: str) -> None:
        tag_l = tag.lower()
        if tag_l in _SKIP_TAGS:
            if self._skip_depth > 0:
                self._skip_depth -= 1
        elif self._skip_depth == 0 and tag_l in _BLOCK_TAGS:
            self._request_space(self.getpos()[0])

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0 or not data:
            return

        line = self.getpos()[0]
        text = data.replace("\r\n", "\n").replace("\r", "\n")
        n = len(text)
        i = 0
        while i < n:
            ch = text[i]
            # Handle hyphenated word broken across lines inside HTML text
            if (
                ch in "-\u00ad\u2010\u2011"
                and self._chars
                and (self._chars[-1].isalnum() or self._chars[-1] == "_")
            ):
                j = i + 1
                while j < n and text[j] in " \t":
                    j += 1
                if j < n and text[j] == "\n":
                    k = j + 1
                    while k < n and text[k] in " \t":
                        k += 1
                    if k < n and (text[k].isalnum() or text[k] == "_"):
                        line += 1
                        i = k
                        continue

            if ch == "\u00ad":
                i += 1
                continue

            if ch.isspace():
                self._request_space(line)
                if ch == "\n":
                    line += 1
                i += 1
                continue

            if self._pending_space:
                self._chars.append(" ")
                self._lines.append(self._pending_space_line)
                self._pending_space = False

            self._chars.append(ch)
            self._lines.append(line)
            i += 1

    def get_clean_text_and_lines(self) -> tuple[str, list[int]]:
        return "".join(self._chars), self._lines


class HtmlReader(FormatReader):
    """Reads HTML files (`.htm`, `.html`), skipping script/style tags and reporting `line N`."""

    format_id = "html"
    display_name = "HTML (.htm / .html)"
    short_label = "HTML"
    extensions = (".htm", ".html")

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

        charset = _sniff_html_charset(raw_bytes)
        raw_text = decode_text_bytes(raw_bytes, preferred_encoding=charset)
        result.units_processed = raw_text.count("\n") + 1

        extractor = _VisibleTextExtractor()
        try:
            extractor.feed(raw_text)
            extractor.close()
        except Exception as exc:  # noqa: BLE001
            result.error = FileError(
                file_rel_path=rel_path,
                error_type="HTML parse error",
                detail=str(exc),
            )
            return result

        clean_text, char_lines = extractor.get_clean_text_and_lines()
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
