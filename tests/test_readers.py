"""Dedicated unit tests for every pluggable format reader (PDF, DOCX, XLSX, VTT, MD, HTML)."""

from __future__ import annotations

import zipfile
from pathlib import Path

from openpyxl import Workbook

from term_finder.excel_report import write_excel_report
from term_finder.models import SearchOptions, SearchReport
from term_finder.readers import (
    DocxReader,
    HtmlReader,
    MarkdownReader,
    PdfReader,
    VttReader,
    XlsxReader,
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


def test_xlsx_reader_sheets_hidden_cached_formulas_self_skip_and_errors(tmp_path: Path) -> None:
    reader = XlsxReader()
    compiled = compile_terms(
        ["commercial lease agreement", "indemnification", "force majeure", "articulo 15", "resume"]
    )
    res = reader.search_file(
        SAMPLES_DIR / "compliance_tracker.xlsx",
        "compliance_tracker.xlsx",
        compiled,
        SearchOptions(),
    )
    assert res.error is None
    locations = {(h.term, h.location) for h in res.hits}
    assert ("commercial lease agreement", "sheet 'Clauses', cell B2") in locations
    assert ("commercial lease agreement", "sheet 'Clauses', cell C2") in locations
    assert ("indemnification", "sheet 'Clauses', cell C3") in locations
    assert ("resume", "sheet 'Clauses', cell C4") in locations
    # Hidden sheet must also be searched
    assert ("force majeure", "sheet 'Hidden Audit', cell A2") in locations
    assert ("articulo 15", "sheet 'Hidden Audit', cell B2") in locations
    # Numeric sort_order must be positive and non-decreasing
    orders = [h.sort_order for h in res.hits]
    assert all(isinstance(o, int) and o > 0 for o in orders)
    assert orders == sorted(orders)

    # Cached formula value test (data_only=True): formula string has no match, cached <v> does
    formula_xlsx = tmp_path / "cached_formula.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Calc"
    ws["B12"] = "PLACEHOLDER"
    wb.save(formula_xlsx)
    with zipfile.ZipFile(formula_xlsx, "r") as zin:
        items = {name: zin.read(name) for name in zin.namelist()}
    sheet_xml = items["xl/worksheets/sheet1.xml"].decode("utf-8")
    # Replace B12 cell with a formula whose cached string value is "indemnification cap"
    start = sheet_xml.index('<c r="B12"')
    end = sheet_xml.index("</c>", start) + len("</c>")
    cached_cell = '<c r="B12" t="str"><f>CONCAT("indem", "nification cap")</f><v>indemnification cap</v></c>'
    items["xl/worksheets/sheet1.xml"] = (sheet_xml[:start] + cached_cell + sheet_xml[end:]).encode("utf-8")
    with zipfile.ZipFile(formula_xlsx, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for name, data in items.items():
            zout.writestr(name, data)

    formula_res = reader.search_file(
        formula_xlsx,
        "cached_formula.xlsx",
        compile_terms(["indemnification cap", "CONCAT"]),
        SearchOptions(),
    )
    assert formula_res.error is None
    assert len(formula_res.hits) == 1
    assert formula_res.hits[0].term == "indemnification cap"
    assert formula_res.hits[0].location == "sheet 'Calc', cell B12"

    # Term Finder's own Excel report should be skipped cleanly
    own_report_path = tmp_path / "term_finder_results.xlsx"
    dummy_report = SearchReport(
        root_folder=tmp_path,
        terms=["indemnification"],
        options=SearchOptions(),
        files_discovered=["doc.pdf"],
    )
    write_excel_report(dummy_report, own_report_path)
    own_res = reader.search_file(
        own_report_path,
        "term_finder_results.xlsx",
        compile_terms(["indemnification", "Term Finder"]),
        SearchOptions(),
    )
    assert own_res.error is None
    assert own_res.hits == []

    # Corrupt .xlsx reported in errors
    corrupt_xlsx = tmp_path / "corrupt.xlsx"
    corrupt_xlsx.write_bytes(b"not a valid xlsx zip")
    corrupt_res = reader.search_file(corrupt_xlsx, "corrupt.xlsx", compiled, SearchOptions())
    assert corrupt_res.error is not None
    assert "xlsx" in corrupt_res.error.error_type.lower()

    # Password-protected (OLE2 encrypted) .xlsx reported in errors
    encrypted_xlsx = tmp_path / "locked.xlsx"
    encrypted_xlsx.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64)
    enc_res = reader.search_file(encrypted_xlsx, "locked.xlsx", compiled, SearchOptions())
    assert enc_res.error is not None
    assert "password" in enc_res.error.error_type.lower()

    # Empty 0-byte .xlsx reported in errors
    empty_xlsx = tmp_path / "empty.xlsx"
    empty_xlsx.write_bytes(b"")
    empty_res = reader.search_file(empty_xlsx, "empty.xlsx", compiled, SearchOptions())
    assert empty_res.error is not None
    assert "empty" in empty_res.error.error_type.lower()

