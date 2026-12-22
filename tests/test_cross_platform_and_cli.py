"""Tests for CLI, cross-platform Windows/macOS helpers, and packaging scripts."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from unittest import mock

import pymupdf
from openpyxl import load_workbook

from term_finder.cli import open_file_in_os, run_cli
from term_finder.gui import select_ui_font_and_theme
from term_finder.models import SearchOptions
from term_finder.ocr import candidate_tesseract_paths
from term_finder.searcher import search_folder

REPO_ROOT = Path(__file__).resolve().parent.parent
SAMPLES_DIR = REPO_ROOT / "samples"


def test_cli_end_to_end(tmp_path: Path) -> None:
    out_xlsx = tmp_path / "cli_results.xlsx"
    rc = run_cli(
        [
            "--folder",
            str(SAMPLES_DIR),
            "--terms-file",
            str(SAMPLES_DIR / "sample_terms.txt"),
            "--output",
            str(out_xlsx),
            "--workers",
            "1",
            "--no-open",
        ]
    )
    assert rc == 0
    assert out_xlsx.exists()
    wb = load_workbook(out_xlsx)
    assert wb["Matches"].max_row > 10


def test_cli_format_filter(tmp_path: Path) -> None:
    out_xlsx = tmp_path / "cli_vtt_only.xlsx"
    rc = run_cli(
        [
            "--folder",
            str(SAMPLES_DIR),
            "--terms",
            "commercial lease agreement",
            "--formats",
            "vtt",
            "--output",
            str(out_xlsx),
            "--workers",
            "1",
            "--no-open",
        ]
    )
    assert rc == 0
    wb = load_workbook(out_xlsx)
    assert wb["Matches"].max_row == 2
    assert wb["Matches"].cell(2, 3).value == "VTT"
    assert wb["Matches"].cell(2, 4).value == "00:00:05"


def test_cli_format_filter_xlsx(tmp_path: Path) -> None:
    out_xlsx = tmp_path / "cli_xlsx_only.xlsx"
    rc = run_cli(
        [
            "--folder",
            str(SAMPLES_DIR),
            "--terms",
            "articulo 15",
            "--formats",
            "xlsx",
            "--output",
            str(out_xlsx),
            "--workers",
            "1",
            "--no-open",
        ]
    )
    assert rc == 0
    wb = load_workbook(out_xlsx)
    assert wb["Matches"].max_row == 2
    assert wb["Matches"].cell(2, 3).value == "XLSX"
    assert wb["Matches"].cell(2, 4).value == "sheet 'Hidden Audit', cell B2"


def test_open_file_in_os_cross_platform(tmp_path: Path) -> None:
    dummy = tmp_path / "results.xlsx"
    dummy.write_bytes(b"xlsx")

    # Windows (os.startfile)
    with mock.patch.object(sys, "platform", "win32"):
        fake_startfile = mock.MagicMock()
        with mock.patch("term_finder.cli.os.startfile", fake_startfile, create=True):
            assert open_file_in_os(dummy) is True
            fake_startfile.assert_called_once_with(str(dummy.resolve()))

    # macOS (open)
    with mock.patch.object(sys, "platform", "darwin"):
        with mock.patch("term_finder.cli.subprocess.Popen") as popen:
            assert open_file_in_os(dummy) is True
            popen.assert_called_once_with(["open", str(dummy.resolve())])

    # Linux (xdg-open)
    with mock.patch.object(sys, "platform", "linux"):
        with mock.patch("term_finder.cli.subprocess.Popen") as popen:
            assert open_file_in_os(dummy) is True
            assert popen.call_args[0][0] == ["xdg-open", str(dummy.resolve())]


def test_paths_with_spaces_accents_and_uppercase_extension(tmp_path: Path) -> None:
    nested = tmp_path / "Case 2026" / "Legal Résumé Docs"
    nested.mkdir(parents=True)
    pdf_path = nested / "Annex Clause.PDF"

    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Indemnification under the commercial lease agreement.")
    doc.save(pdf_path)
    doc.close()

    report = search_folder(tmp_path, ["indemnification"], SearchOptions(workers=1))
    assert report.files_discovered == ["Case 2026/Legal Résumé Docs/Annex Clause.PDF"]
    assert len(report.hits) == 1


def test_cross_platform_gui_fonts_and_themes() -> None:
    font_win, theme_win = select_ui_font_and_theme("win32", ("winnative", "clam", "vista"))
    assert font_win == "Segoe UI"
    assert theme_win == "vista"

    font_mac, theme_mac = select_ui_font_and_theme("darwin", ("aqua", "clam", "default"))
    assert font_mac == "Helvetica Neue"
    assert theme_mac == "aqua"

    font_lin, theme_lin = select_ui_font_and_theme("linux", ("clam", "default"))
    assert font_lin == "DejaVu Sans"
    assert theme_lin == "clam"


def test_cross_platform_tesseract_candidates() -> None:
    win_paths = candidate_tesseract_paths("win32")
    assert any("Tesseract-OCR" in p and p.endswith("tesseract.exe") for p in win_paths)

    mac_paths = candidate_tesseract_paths("darwin")
    assert "/opt/homebrew/bin/tesseract" in mac_paths


def test_launchers_license_and_workflow_valid() -> None:
    mac_launcher = REPO_ROOT / "Start (Mac).command"
    win_launcher = REPO_ROOT / "Start (Windows).bat"
    workflow = REPO_ROOT / ".github" / "workflows" / "build.yml"
    license_file = REPO_ROOT / "LICENSE"

    assert mac_launcher.is_file()
    assert win_launcher.is_file()
    assert workflow.is_file()
    assert license_file.is_file()

    if sys.platform != "win32":
        check = subprocess.run(["bash", "-n", str(mac_launcher)], capture_output=True, text=True)
        assert check.returncode == 0, check.stderr

    win_bytes = win_launcher.read_bytes()
    assert b"\r\n" in win_bytes
    assert b"https://www.python.org/downloads/windows/" in win_bytes
