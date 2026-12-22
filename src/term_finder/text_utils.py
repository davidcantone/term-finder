"""Text normalization, hyphenation/line-break joining, and context snippet extraction."""

from __future__ import annotations

import codecs
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

# Common line-end hyphens in extracted text: ASCII hyphen, soft hyphen, Unicode hyphens.
_HYPHEN_CHARS = frozenset("-\u00ad\u2010\u2011")
_HYPHEN_LINEBREAK_RE = re.compile(r"(?<=\w)[-\u00ad\u2010\u2011][ \t]*\n[ \t]*(?=\w)")
_WHITESPACE_RE = re.compile(r"\s+")
_SENTENCE_END_RE = re.compile(r"[.!?…]+(?:\s|$)")


@dataclass(frozen=True)
class CompiledTerm:
    """Original search term paired with its normalized regex pattern."""

    original: str
    normalized: str
    pattern: re.Pattern[str]


def decode_text_bytes(
    raw_bytes: bytes, *, preferred_encoding: str | None = None
) -> str:
    """Decode raw bytes using BOM, optional preferred encoding, UTF-8, or CP1252/Latin-1."""
    if raw_bytes.startswith(codecs.BOM_UTF8):
        return raw_bytes.decode("utf-8-sig", errors="replace")
    if raw_bytes.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return raw_bytes.decode("utf-16", errors="replace")

    encodings: list[str] = []
    if preferred_encoding:
        encodings.append(preferred_encoding)
    encodings.extend(["utf-8", "cp1252", "latin-1"])

    seen: set[str] = set()
    for enc in encodings:
        key = enc.lower().strip()
        if not key or key in seen:
            continue
        seen.add(key)
        try:
            return raw_bytes.decode(key)
        except (LookupError, UnicodeDecodeError):
            continue
    return raw_bytes.decode("utf-8", errors="replace")


def clean_text_block(raw_text: str) -> str:
    """Clean extracted text while preserving natural readability.

    - Rejoins words hyphenated at line ends (e.g. "agree-\\nment" -> "agreement").
    - Collapses line breaks and repeated whitespace into single spaces so multi-word
      phrases match even when wrapped across lines.
    """
    if not raw_text:
        return ""
    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    text = _HYPHEN_LINEBREAK_RE.sub("", text)
    text = text.replace("\u00ad", "")
    text = _WHITESPACE_RE.sub(" ", text).strip()
    return text


def clean_text_with_line_map(raw_text: str) -> tuple[str, list[int]]:
    """Clean multi-line text while tracking the 1-indexed source line number of every
    character in the cleaned output.

    Enables multi-line and hyphenated phrase matching while reporting exact starting
    line numbers for Markdown and HTML files.
    """
    if not raw_text:
        return "", []

    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    n = len(text)
    out_chars: list[str] = []
    char_lines: list[int] = []
    line = 1
    i = 0
    pending_space = False
    pending_space_line = 1

    while i < n:
        ch = text[i]

        # Rejoin hyphenated word broken across a line boundary
        if (
            ch in _HYPHEN_CHARS
            and out_chars
            and (out_chars[-1].isalnum() or out_chars[-1] == "_")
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
            if not pending_space and out_chars:
                pending_space = True
                pending_space_line = line
            if ch == "\n":
                line += 1
            i += 1
            continue

        if pending_space:
            out_chars.append(" ")
            char_lines.append(pending_space_line)
            pending_space = False

        out_chars.append(ch)
        char_lines.append(line)
        i += 1

    return "".join(out_chars), char_lines


def _normalize_char(
    ch: str, *, case_sensitive: bool, accent_sensitive: bool
) -> str:
    """Normalize a single character (NFKD ligatures, diacritics, and case)."""
    decomposed = unicodedata.normalize("NFKD", ch)
    if not accent_sensitive:
        decomposed = "".join(
            c for c in decomposed if unicodedata.category(c) != "Mn"
        )
    else:
        decomposed = unicodedata.normalize("NFC", decomposed)
    if not case_sensitive:
        decomposed = decomposed.lower()
    return decomposed


def normalize_with_map(
    clean_text: str,
    *,
    case_sensitive: bool = False,
    accent_sensitive: bool = False,
) -> tuple[str, list[int]]:
    """Return `(normalized_text, index_map)` mapping each normalized index back to `clean_text`."""
    norm_chars: list[str] = []
    index_map: list[int] = []
    for idx, ch in enumerate(clean_text):
        norm = _normalize_char(
            ch, case_sensitive=case_sensitive, accent_sensitive=accent_sensitive
        )
        for nc in norm:
            norm_chars.append(nc)
            index_map.append(idx)
    return "".join(norm_chars), index_map


def normalize_string(
    text: str,
    *,
    case_sensitive: bool = False,
    accent_sensitive: bool = False,
) -> str:
    """Normalize a term or string for matching."""
    cleaned = clean_text_block(text)
    normalized, _ = normalize_with_map(
        cleaned, case_sensitive=case_sensitive, accent_sensitive=accent_sensitive
    )
    return normalized


def parse_terms_text(raw_text: str) -> list[str]:
    """Parse multi-line input into a clean, deduplicated list of search terms."""
    seen: set[str] = set()
    terms: list[str] = []
    for line in raw_text.splitlines():
        term = _WHITESPACE_RE.sub(" ", line).strip()
        if not term:
            continue
        key = term.casefold()
        if key not in seen:
            seen.add(key)
            terms.append(term)
    return terms


def load_terms_file(path: str | bytes | Path) -> list[str]:
    """Load search terms from a .txt file (UTF-8 with CP1252/Latin-1 fallback)."""
    file_path = Path(str(path))
    content = decode_text_bytes(file_path.read_bytes())
    return parse_terms_text(content)


def compile_terms(
    terms: list[str],
    *,
    whole_word: bool = False,
    case_sensitive: bool = False,
    accent_sensitive: bool = False,
) -> list[CompiledTerm]:
    """Compile search terms into regex patterns ready for matching."""
    compiled: list[CompiledTerm] = []
    for original in terms:
        norm = normalize_string(
            original,
            case_sensitive=case_sensitive,
            accent_sensitive=accent_sensitive,
        )
        if not norm:
            continue
        escaped = re.escape(norm)
        if whole_word:
            prefix = r"(?<!\w)" if norm[0].isalnum() or norm[0] == "_" else ""
            suffix = r"(?!\w)" if norm[-1].isalnum() or norm[-1] == "_" else ""
            pattern_str = f"{prefix}{escaped}{suffix}"
        else:
            pattern_str = escaped
        compiled.append(
            CompiledTerm(
                original=original,
                normalized=norm,
                pattern=re.compile(pattern_str),
            )
        )
    return compiled


def extract_context_snippet(
    clean_text: str, start: int, end: int, *, max_radius: int = 160
) -> str:
    """Extract roughly one sentence around match span `[start, end)`.

    Expands to sentence boundaries within `max_radius` characters on each side;
    if none is found, trims on word boundaries and adds an ellipsis.
    """
    n = len(clean_text)
    if n == 0:
        return ""

    left_limit = max(0, start - max_radius)
    left_window = clean_text[left_limit:start]
    sentence_starts = list(_SENTENCE_END_RE.finditer(left_window))
    if sentence_starts:
        snippet_start = left_limit + sentence_starts[-1].end()
        prefix_ellipsis = False
    elif left_limit == 0:
        snippet_start = 0
        prefix_ellipsis = False
    else:
        space_pos = clean_text.find(" ", left_limit, start)
        snippet_start = space_pos + 1 if space_pos != -1 else left_limit
        prefix_ellipsis = True

    right_limit = min(n, end + max_radius)
    right_window = clean_text[end:right_limit]
    right_match = _SENTENCE_END_RE.search(right_window)
    if right_match:
        snippet_end = end + right_match.end()
        suffix_ellipsis = False
    elif right_limit == n:
        snippet_end = n
        suffix_ellipsis = False
    else:
        space_pos = clean_text.rfind(" ", end, right_limit)
        snippet_end = space_pos if space_pos != -1 else right_limit
        suffix_ellipsis = True

    snippet = clean_text[snippet_start:snippet_end].strip()
    if prefix_ellipsis and snippet:
        snippet = f"…{snippet}"
    if suffix_ellipsis and snippet:
        snippet = f"{snippet}…"
    return snippet


def find_matches_in_clean_text(
    clean_text: str,
    compiled_terms: list[CompiledTerm],
    *,
    case_sensitive: bool = False,
    accent_sensitive: bool = False,
    snippet_radius: int = 160,
) -> list[tuple[str, int, int, str]]:
    """Find all compiled terms in already-cleaned text.

    Returns tuples `(original_term, clean_start, clean_end, context_snippet)`.
    """
    if not clean_text or not compiled_terms:
        return []

    norm_text, index_map = normalize_with_map(
        clean_text,
        case_sensitive=case_sensitive,
        accent_sensitive=accent_sensitive,
    )
    if not norm_text:
        return []

    results: list[tuple[str, int, int, str]] = []
    for ct in compiled_terms:
        for match in ct.pattern.finditer(norm_text):
            m_start, m_end = match.start(), match.end()
            if m_start >= len(index_map) or m_end == 0:
                continue
            clean_start = index_map[m_start]
            clean_end = index_map[m_end - 1] + 1
            snippet = extract_context_snippet(
                clean_text, clean_start, clean_end, max_radius=snippet_radius
            )
            results.append((ct.original, clean_start, clean_end, snippet))
    return results


def find_matches_in_text_block(
    raw_text: str,
    compiled_terms: list[CompiledTerm],
    *,
    case_sensitive: bool = False,
    accent_sensitive: bool = False,
    snippet_radius: int = 160,
) -> list[tuple[str, str]]:
    """Search a raw text block and return `(original_term, context_snippet)` pairs."""
    clean_text = clean_text_block(raw_text)
    matches = find_matches_in_clean_text(
        clean_text,
        compiled_terms,
        case_sensitive=case_sensitive,
        accent_sensitive=accent_sensitive,
        snippet_radius=snippet_radius,
    )
    return [(term, snippet) for term, _, _, snippet in matches]
