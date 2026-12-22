"""Tests for the generated Excel (.xlsx) workbook structure and contents."""

from __future__ import annotations

from pathlib import Path

from openpyxl import load_workbook

from term_finder.excel_report import write_excel_report
from term_finder.models import SearchOptions
from term_finder.searcher import search_folder
from term_finder.text_utils import load_terms_file

REPO_ROOT = Path(__file__).resolve().parent.parent
SAMPLES_DIR = REPO_ROOT / "samples"


def test_excel_report_structure_and_contents(tmp_path: Path) -> None:
    terms = load_terms_file(SAMPLES_DIR / "sample_terms.txt")
    report = search_folder(SAMPLES_DIR, terms, SearchOptions(workers=1))

    out_xlsx = tmp_path / "term_finder_test.xlsx"
    saved = write_excel_report(report, out_xlsx)
    assert saved.exists()

    wb = load_workbook(saved)
    assert wb.sheetnames == ["Matches", "Summary", "Scanned & errors"]

    # Sheet 1: Matches
    ws_matches = wb["Matches"]
    headers = [ws_matches.cell(1, c).value for c in range(1, 7)]
    assert headers == ["Term", "File", "Format", "Location", "Order", "Context"]
    assert ws_matches.max_row == len(report.hits) + 1

    seen_formats = set()
    for row in range(2, ws_matches.max_row + 1):
        assert ws_matches.cell(row, 1).value in terms
        seen_formats.add(ws_matches.cell(row, 3).value)
        assert isinstance(ws_matches.cell(row, 4).value, str)
        assert isinstance(ws_matches.cell(row, 5).value, int)
        assert len(str(ws_matches.cell(row, 6).value)) > 10
    assert seen_formats == {"PDF", "DOCX", "XLSX", "VTT", "MD", "HTML"}

    # Sheet 2: Summary
    ws_sum = wb["Summary"]
    all_values = [
        ws_sum.cell(r, c).value
        for r in range(1, ws_sum.max_row + 1)
        for c in range(1, ws_sum.max_column + 1)
    ]
    assert "Matches by term and file" in all_values
    assert "Terms with zero matches" in all_values
    assert "reverse mortgage" in all_values

    total_row_idx = None
    for r in range(1, ws_sum.max_row + 1):
        if ws_sum.cell(r, 1).value == "TOTAL":
            total_row_idx = r
            break
    assert total_row_idx is not None
    assert ws_sum.cell(total_row_idx, len(terms) + 2).value == len(report.hits)

    # Sheet 3: Scanned & errors
    ws_issues = wb["Scanned & errors"]
    issues_values = [
        ws_issues.cell(r, c).value
        for r in range(1, ws_issues.max_row + 1)
        for c in range(1, 4)
    ]
    assert "corrupt_file.pdf" in issues_values
    assert "scanned_appendix.pdf" in issues_values
    assert "page without text (scanned)" in issues_values
