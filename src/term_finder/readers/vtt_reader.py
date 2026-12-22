"""WebVTT (.vtt) subtitle reader supporting cross-cue phrase matching and cue timestamps."""

from __future__ import annotations

import bisect
import html
import re
from dataclasses import dataclass
from pathlib import Path

from ..models import FileError, FileSearchResult, SearchHit, SearchOptions
from ..text_utils import (
    CompiledTerm,
    clean_text_block,
    decode_text_bytes,
    find_matches_in_clean_text,
)
from .base import FormatReader

# Matches WebVTT cue timing lines: "00:01:02.300 --> 00:01:05.000 ..." or "01:02.300 --> 01:05.000"
_TIMING_LINE_RE = re.compile(
    r"^\s*(?:(?P<h>\d{1,3}):)?(?P<m>\d{2}):(?P<s>\d{2})(?:[.,]\d{1,3})?\s*-->\s*"
)
# Strips WebVTT cue tags: <c>, </c>, <c.color>, <v Speaker>, </v>, <00:01:02.000>, <i>, <b>, etc.
_VTT_TAG_RE = re.compile(r"</?(?:[a-zA-Z][^>]*|\d{1,3}:\d{2}(?::\d{2})?[.,]\d{1,3})>")


@dataclass(frozen=True)
class VttCue:
    """A parsed WebVTT subtitle cue with normalized start timestamp and clean text."""

    start_timestamp: str
    start_seconds: int
    text: str


def _parse_vtt_cues(raw_text: str) -> list[VttCue]:
    """Parse WebVTT content into ordered cues, skipping headers/NOTE/STYLE/REGION blocks."""
    normalized = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    blocks = re.split(r"\n[ \t]*\n+", normalized.strip())
    cues: list[VttCue] = []

    for block in blocks:
        lines = [ln for ln in block.splitlines() if ln.strip() != ""]
        if not lines:
            continue

        first_upper = lines[0].strip().upper()
        if (
            first_upper.startswith("WEBVTT")
            or first_upper.startswith("NOTE")
            or first_upper.startswith("STYLE")
            or first_upper.startswith("REGION")
        ):
            continue

        timing_idx = -1
        timing_match = None
        for idx, line in enumerate(lines):
            m = _TIMING_LINE_RE.match(line)
            if m:
                timing_idx = idx
                timing_match = m
                break

        if timing_match is None:
            continue

        hours = int(timing_match.group("h") or 0)
        minutes = int(timing_match.group("m"))
        seconds = int(timing_match.group("s"))
        total_seconds = hours * 3600 + minutes * 60 + seconds
        start_ts = f"{hours:02d}:{minutes:02d}:{seconds:02d}"

        payload_lines = lines[timing_idx + 1 :]
        if not payload_lines:
            continue

        raw_payload = "\n".join(payload_lines)
        stripped_tags = _VTT_TAG_RE.sub("", raw_payload)
        unescaped = html.unescape(stripped_tags)
        clean_payload = clean_text_block(unescaped)
        if not clean_payload:
            continue

        cues.append(
            VttCue(
                start_timestamp=start_ts,
                start_seconds=total_seconds,
                text=clean_payload,
            )
        )

    return cues


class VttReader(FormatReader):
    """Reads WebVTT subtitle files (`*.vtt`, including `*.cc.vtt`, `*.en.vtt`).

    Joins consecutive cues so phrases spanning cue boundaries still match, and reports
    the start timestamp (`HH:MM:SS`) of the cue where each match begins.
    """

    format_id = "vtt"
    display_name = "WebVTT Subtitles (.vtt)"
    short_label = "VTT"
    extensions = (".vtt",)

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
        cues = _parse_vtt_cues(raw_text)
        result.units_processed = len(cues)
        if not cues:
            return result

        # Concatenate cues with single spaces and track each cue's start offset
        parts: list[str] = []
        cue_starts: list[int] = []
        cursor = 0
        for cue in cues:
            if parts:
                parts.append(" ")
                cursor += 1
            cue_starts.append(cursor)
            parts.append(cue.text)
            cursor += len(cue.text)

        combined_text = "".join(parts)
        matches = find_matches_in_clean_text(
            combined_text,
            compiled_terms,
            case_sensitive=options.case_sensitive,
            accent_sensitive=options.accent_sensitive,
            snippet_radius=options.snippet_radius,
        )

        for term, clean_start, _clean_end, snippet in matches:
            cue_idx = bisect.bisect_right(cue_starts, clean_start) - 1
            cue_idx = max(0, min(cue_idx, len(cues) - 1))
            cue = cues[cue_idx]
            result.hits.append(
                SearchHit(
                    term=term,
                    file_rel_path=rel_path,
                    location=cue.start_timestamp,
                    sort_order=cue.start_seconds,
                    context=snippet,
                    format_label=self.short_label,
                )
            )

        return result
