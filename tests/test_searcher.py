"""Tests for the multi-format search engine (discovery, format filters, encrypted/corrupt, parallel)."""

from __future__ import annotations

import threading
from pathlib import Path

import pymupdf

from term_finder.models import SearchOptions
from term_finder.searcher import search_folder
from term_finder.text_utils import load_terms_file

REPO_ROOT = Path(__file__).resolve().parent.parent
SAMPLES_DIR = REPO_ROOT / "samples"


def test_search_all_formats_in_samples() -> None:
    terms = load_terms_file(SAMPLES_DIR / "sample_terms.txt")
    report = search_folder(SAMPLES_DIR, terms, SearchOptions(workers=1))

    expected_files = {
        "compliance_tracker.xlsx",
        "corrupt_file.pdf",
        "lease_agreement.pdf",
        "meeting_transcript.en.vtt",
        "policy_notes.md",
        "scanned_appendix.pdf",
        "service_contract.docx",
        "subfolder/claim_notice.pdf",
        "terms_of_service.html",
    }
    assert set(report.files_discovered) == expected_files
    assert report.zero_hit_terms() == ["reverse mortgage"]

    formats_matched = {h.format_label for h in report.hits}
    assert formats_matched == {"PDF", "DOCX", "XLSX", "VTT", "MD", "HTML"}

    assert len(report.scanned_pages) == 1
    assert report.scanned_pages[0].file_rel_path == "scanned_appendix.pdf"
    assert report.scanned_pages[0].status == "page without text (scanned)"

    assert len(report.errors) == 1
    assert report.errors[0].file_rel_path == "corrupt_file.pdf"


def test_format_filtering() -> None:
    terms = load_terms_file(SAMPLES_DIR / "sample_terms.txt")
    report = search_folder(
        SAMPLES_DIR,
        terms,
        SearchOptions(workers=1, enabled_formats=("vtt", "md")),
    )
    assert set(report.files_discovered) == {"meeting_transcript.en.vtt", "policy_notes.md"}
    assert {h.format_label for h in report.hits} == {"VTT", "MD"}


def test_encrypted_pdf_is_skipped_and_reported(tmp_path: Path) -> None:
    enc_pdf = tmp_path / "encrypted_secret.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Confidential commercial lease agreement.")
    doc.save(
        enc_pdf,
        encryption=pymupdf.PDF_ENCRYPT_AES_256,
        user_pw="secret123",
        owner_pw="owner456",
    )
    doc.close()

    report = search_folder(tmp_path, ["lease"], SearchOptions(workers=1))
    assert len(report.hits) == 0
    assert len(report.errors) == 1
    assert report.errors[0].file_rel_path == "encrypted_secret.pdf"
    assert "encrypted" in report.errors[0].error_type.lower()


def test_parallel_and_sequential_produce_identical_results() -> None:
    terms = load_terms_file(SAMPLES_DIR / "sample_terms.txt")
    seq = search_folder(SAMPLES_DIR, terms, SearchOptions(workers=1))
    par = search_folder(SAMPLES_DIR, terms, SearchOptions(workers=2))

    assert [
        (h.term, h.file_rel_path, h.location, h.sort_order, h.context) for h in seq.hits
    ] == [
        (h.term, h.file_rel_path, h.location, h.sort_order, h.context) for h in par.hits
    ]
    assert seq.scanned_pages == par.scanned_pages
    assert [e.file_rel_path for e in seq.errors] == [e.file_rel_path for e in par.errors]


def test_cancel_event_stops_search() -> None:
    cancel = threading.Event()
    cancel.set()
    report = search_folder(
        SAMPLES_DIR, ["lease"], SearchOptions(workers=1), cancel_event=cancel
    )
    assert report.cancelled is True
    assert len(report.hits) == 0
