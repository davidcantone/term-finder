"""Dedicated unit tests for every pluggable format reader (PDF, VTT, MD, DOCX, HTML)."""

from __future__ import annotations

from pathlib import Path

from term_finder.models import SearchOptions
from term_finder.readers import (
    DocxReader,
    HtmlReader,
    MarkdownReader,
    PdfReader,
    VttReader,
)
from term_finder.text_utils import compile_terms

REPO_ROOT = Path(__file__).resolve().parent.parent
SAMPLES_DIR = REPO_ROOT / "samples"


def test_pdf_reader_pages_and_scanned_detection() -> None:
    reader = PdfReader()
    compiled = compile_terms(["commercial lease agreement", "indemnification", "lease"])

    res = reader.search_file(
        SAMPLES_DIR / "lease_agreement.pdf",
        "lease_agreement.pdf",
        compiled,
        SearchOptions(),
    )
    locs = {(h.term, h.location, h.sort_order) for h in res.hits}
    assert ("commercial lease agreement", "p. 1", 1) in locs
    assert ("indemnification", "p. 2", 2) in locs
    assert ("lease", "p. 3", 3) in locs

    scanned_res = reader.search_file(
        SAMPLES_DIR / "scanned_appendix.pdf",
        "scanned_appendix.pdf",
        compiled,
        SearchOptions(),
    )
    assert len(scanned_res.scanned_pages) == 1
    assert scanned_res.scanned_pages[0].page == 2
    assert scanned_res.scanned_pages[0].status == "page without text (scanned)"


def test_vtt_reader_tags_timestamps_and_cross_cue_phrases(tmp_path: Path) -> None:
    reader = VttReader()
    vtt_file = tmp_path / "lecture.cc.vtt"
    assert reader.matches_path(vtt_file)

    compiled = compile_terms(
        ["commercial lease agreement", "indemnification", "force majeure", "articulo 15"]
    )
    res = reader.search_file(
        SAMPLES_DIR / "meeting_transcript.en.vtt",
        "meeting_transcript.en.vtt",
        compiled,
        SearchOptions(),
    )
    by_term = {h.term: (h.location, h.sort_order, h.context) for h in res.hits}
    # Phrase spanning cue 1 (00:00:05) and cue 2 (00:00:09)
    assert by_term["commercial lease agreement"][0] == "00:00:05"
    assert by_term["commercial lease agreement"][1] == 5
    assert "<v" not in by_term["commercial lease agreement"][2]
    assert "<c" not in by_term["commercial lease agreement"][2]
    assert by_term["indemnification"][0] == "00:01:12"
    assert by_term["indemnification"][1] == 72
    assert by_term["articulo 15"][0] == "00:02:05"
    assert by_term["articulo 15"][1] == 125


def test_markdown_reader_line_numbers_and_hyphenation() -> None:
    reader = MarkdownReader()
    compiled = compile_terms(
        ["commercial lease agreement", "indemnification", "force majeure", "resume"]
    )
    res = reader.search_file(
        SAMPLES_DIR / "policy_notes.md",
        "policy_notes.md",
        compiled,
        SearchOptions(),
    )
    by_term = {h.term: (h.location, h.sort_order) for h in res.hits}
    assert by_term["commercial lease agreement"] == ("line 5", 5)
    assert by_term["indemnification"] == ("line 10", 10)
    assert by_term["force majeure"] == ("line 11", 11)
    assert by_term["resume"] == ("line 12", 12)


def test_docx_reader_paragraphs_tables_headers_footers_footnotes_and_corrupt(tmp_path: Path) -> None:
    reader = DocxReader()
    compiled = compile_terms(
        ["commercial lease agreement", "indemnification", "force majeure", "articulo 15", "resume"]
    )
    res = reader.search_file(
        SAMPLES_DIR / "service_contract.docx",
        "service_contract.docx",
        compiled,
        SearchOptions(),
    )
    locations = {(h.term, h.location) for h in res.hits}
    assert ("commercial lease agreement", "para. 2") in locations
    assert ("resume", "para. 3") in locations
    assert ("force majeure", "table 1 (row 2, col 2)") in locations
    assert ("commercial lease agreement", "header (sec. 1)") in locations
    assert ("articulo 15", "footer (sec. 1)") in locations
    assert ("indemnification", "footnote 1") in locations

    # Corrupt .docx should be reported cleanly without crashing
    bad_docx = tmp_path / "broken.docx"
    bad_docx.write_bytes(b"not a valid zip archive")
    bad_res = reader.search_file(bad_docx, "broken.docx", compiled, SearchOptions())
    assert bad_res.error is not None
    assert "docx" in bad_res.error.error_type.lower()


def test_html_reader_skips_script_style_decodes_entities_and_handles_cp1252(tmp_path: Path) -> None:
    reader = HtmlReader()
    compiled = compile_terms(
        ["commercial lease agreement", "articulo 15", "force majeure", "resume", "indemnification"]
    )
    res = reader.search_file(
        SAMPLES_DIR / "terms_of_service.html",
        "terms_of_service.html",
        compiled,
        SearchOptions(),
    )
    terms_found = {h.term for h in res.hits}
    # "commercial lease agreement" only appears inside <script>, so it must NOT match
    assert "commercial lease agreement" not in terms_found
    assert {"articulo 15", "force majeure", "resume", "indemnification"} <= terms_found

    by_term = {h.term: (h.location, h.sort_order) for h in res.hits}
    assert by_term["articulo 15"][0].startswith("line ")
    assert by_term["articulo 15"][1] >= 15

    # Verify CP1252-encoded .htm with <meta charset="windows-1252">
    cp1252_htm = tmp_path / "legacy.htm"
    html_str = (
        '<html><head><meta charset="windows-1252"></head>\n'
        "<body>\n<p>Revisión del artículo 15.</p>\n</body></html>\n"
    )
    cp1252_htm.write_bytes(html_str.encode("cp1252"))
    cp_res = reader.search_file(cp1252_htm, "legacy.htm", compiled, SearchOptions())
    assert len(cp_res.hits) == 1
    assert cp_res.hits[0].term == "articulo 15"
    assert cp_res.hits[0].location == "line 3"
