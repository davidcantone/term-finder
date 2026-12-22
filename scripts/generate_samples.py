"""Generate fake, non-sensitive sample documents across all 6 supported formats."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pymupdf
from docx import Document
from openpyxl import Workbook


def _create_text_pdf(path: Path, pages: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open()
    for page_text in pages:
        page = doc.new_page(width=595, height=842)
        rect = pymupdf.Rect(56, 64, 539, 780)
        page.insert_textbox(rect, page_text, fontsize=11, fontname="helv", lineheight=1.35)
    doc.save(path)
    doc.close()


def _create_scanned_pdf(path: Path) -> None:
    """Create a 2-page PDF: page 1 has digital text, page 2 is image-only (no text layer)."""
    path.parent.mkdir(parents=True, exist_ok=True)

    tmp_doc = pymupdf.open()
    tmp_page = tmp_doc.new_page(width=595, height=842)
    tmp_page.insert_textbox(
        pymupdf.Rect(70, 100, 520, 400),
        "SCANNED APPENDIX (IMAGE ONLY)\n\n"
        "This page is rasterized as an image with no embedded text layer.\n"
        "It verifies automatic detection of scanned pages.",
        fontsize=14,
        fontname="helv",
    )
    pix = tmp_page.get_pixmap(dpi=100)
    img_bytes = pix.tobytes("jpg", jpg_quality=75)
    tmp_doc.close()

    doc = pymupdf.open()
    p1 = doc.new_page(width=595, height=842)
    p1.insert_textbox(
        pymupdf.Rect(56, 64, 539, 780),
        "CONTRACT APPENDIX (SAMPLE)\n\n"
        "Page 1 has a normal text layer. This appendix confirms that the LEASE "
        "remains subject to the annual review described in section 3.",
        fontsize=11,
        fontname="helv",
        lineheight=1.35,
    )
    p2 = doc.new_page(width=595, height=842)
    p2.insert_image(pymupdf.Rect(0, 0, 595, 842), stream=img_bytes)
    doc.save(path)
    doc.close()


def _create_sample_docx(path: Path) -> None:
    """Create a sample Word (.docx) file with paragraphs, table, header, footer, and footnote."""
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = Document()

    section = doc.sections[0]
    section.header.paragraphs[0].text = "Confidential Draft — Commercial Lease Agreement"
    section.footer.paragraphs[0].text = "Reference: Artículo 15 Compliance Review"

    doc.add_heading("Service & Lease Summary (Fictional Sample)", level=1)
    doc.add_paragraph(
        "The parties acknowledge the commercial lease agreement and agree to standard "
        "indemnification terms."
    )
    doc.add_paragraph(
        "Each applicant must submit an updated résumé before the review deadline."
    )

    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Clause"
    table.cell(0, 1).text = "Summary"
    table.cell(1, 0).text = "Force Majeure"
    table.cell(1, 1).text = "Written notice of force majeure must be sent within ten days."

    doc.save(path)

    # Inject a valid word/footnotes.xml part into the .docx zip to verify footnote extraction
    footnotes_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:footnotes xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:footnote w:type="separator" w:id="-1"><w:p><w:r><w:separator/></w:r></w:p></w:footnote>'
        '<w:footnote w:id="1">'
        "<w:p><w:r><w:t>Footnote 1: Further indemnification details appear in Annex B.</w:t></w:r></w:p>"
        "</w:footnote>"
        "</w:footnotes>"
    ).encode("utf-8")
    with zipfile.ZipFile(path, "a", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("word/footnotes.xml", footnotes_xml)


def _create_sample_vtt(path: Path) -> None:
    """Create a sample WebVTT subtitle file with speaker/cue tags and cross-cue phrase."""
    path.parent.mkdir(parents=True, exist_ok=True)
    content = """WEBVTT

NOTE
Fictional meeting transcript for automated testing.

00:00:05.000 --> 00:00:09.500
<v Alice>Welcome everyone. Today we are reviewing the commercial</v>

00:00:09.600 --> 00:00:14.200
<v Alice><c.highlight>lease agreement</c> and its renewal schedule.</v>

00:01:12.000 --> 00:01:18.000
<v Bob>We should also verify the indemnification cap &amp; force majeure clause.</v>

00:02:05.300 --> 00:02:10.000
<v Alice>Agreed, let us double-check artículo 15 before signing.</v>
"""
    path.write_text(content, encoding="utf-8")


def _create_sample_markdown(path: Path) -> None:
    """Create a sample Markdown document with multi-line phrases and hyphenation."""
    path.parent.mkdir(parents=True, exist_ok=True)
    content = """# Policy Notes (Fictional Sample)

## 1. Review Checklist

All teams must verify the commercial
lease agreement before final approval.

## 2. Risk & Indemnification

Standard indemni-
fication clauses apply unless a documented force majeure event occurs.
Applicants should attach their résumé to the compliance packet.
"""
    path.write_text(content, encoding="utf-8")


def _create_sample_html(path: Path) -> None:
    """Create a sample HTML file with script/style tags, entities, and visible body text."""
    path.parent.mkdir(parents=True, exist_ok=True)
    content = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Terms of Service</title>
  <style>
    /* force majeure inside CSS must be ignored */
    body { font-family: sans-serif; }
  </style>
  <script>
    const hiddenTerm = "commercial lease agreement";
  </script>
</head>
<body>
  <h1>Terms of Service (Fictional Sample)</h1>
  <p>Under <strong>art&iacute;culo 15</strong>, neither party is liable for delays caused by
  force majeure events.</p>
  <p>Please send your r&eacute;sum&eacute; &amp; indemnification certificate to the review desk.</p>
</body>
</html>
"""
    path.write_text(content, encoding="utf-8")


def _create_sample_xlsx(path: Path) -> None:
    """Create a sample Excel (.xlsx) workbook with visible and hidden sheets."""
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()

    ws_clauses = wb.active
    ws_clauses.title = "Clauses"
    ws_clauses.append(["Reference", "Topic", "Notes"])
    ws_clauses.append(
        [
            "CL-01",
            "Commercial Lease Agreement",
            "Annual renewal schedule for the commercial lease agreement.",
        ]
    )
    ws_clauses.append(
        [
            "CL-02",
            "Indemnification",
            "Standard indemnification cap applies per section 2.",
        ]
    )
    ws_clauses.append(
        [
            "CL-03",
            "Applicants",
            "Each candidate must attach an updated résumé before review.",
        ]
    )

    ws_hidden = wb.create_sheet(title="Hidden Audit")
    ws_hidden.sheet_state = "hidden"
    ws_hidden.append(["Audit Item", "Detail"])
    ws_hidden.append(
        [
            "Force Majeure Check",
            "Verify force majeure notice window under artículo 15.",
        ]
    )

    wb.save(path)


def generate_all_samples(target_dir: Path) -> None:
    """Generate sample files for all 6 supported formats in `target_dir`."""
    target_dir.mkdir(parents=True, exist_ok=True)

    _create_text_pdf(
        target_dir / "lease_agreement.pdf",
        [
            (
                "COMMERCIAL LEASE AGREEMENT (FICTIONAL SAMPLE)\n\n"
                "Dated January 10, 2026. The parties enter into this commercial\n"
                "lease agreement pursuant to artículo 15 of the fictional code.\n\n"
                "SECTION 1. Term. The initial duration of this lease agree-\n"
                "ment shall be five years."
            ),
            (
                "SECTION 2. Indemnification and Force Majeure.\n\n"
                "Upon early termination, the tenant shall provide indemni-\n"
                "fication equal to one month of rent per remaining year.\n\n"
                "Any claim of force\n"
                "majeure must be delivered in writing within ten days."
            ),
            (
                "SECTION 3. Governing Law.\n\n"
                "Any dispute concerning this LEASE shall be resolved under local jurisdiction."
            ),
        ],
    )

    _create_text_pdf(
        target_dir / "subfolder" / "claim_notice.pdf",
        [
            (
                "CLAIM NOTICE (FICTIONAL SAMPLE)\n\n"
                "On February 15, counsel delivered notice citing artículo 15 "
                "and requesting review of the indemnification schedule."
            ),
            (
                "Conclusion.\n\n"
                "No force majeure condition applies to this delay."
            ),
        ],
    )

    _create_scanned_pdf(target_dir / "scanned_appendix.pdf")

    corrupt_path = target_dir / "corrupt_file.pdf"
    corrupt_path.write_bytes(b"%PDF-1.4\ntruncated invalid pdf payload for testing\n")

    _create_sample_docx(target_dir / "service_contract.docx")
    _create_sample_xlsx(target_dir / "compliance_tracker.xlsx")
    _create_sample_vtt(target_dir / "meeting_transcript.en.vtt")
    _create_sample_markdown(target_dir / "policy_notes.md")
    _create_sample_html(target_dir / "terms_of_service.html")

    terms_path = target_dir / "sample_terms.txt"
    terms_path.write_text(
        "\n".join(
            [
                "commercial lease agreement",
                "indemnification",
                "force majeure",
                "articulo 15",
                "resume",
                "reverse mortgage",
            ]
        )
        + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    repo_root = Path(__file__).resolve().parent.parent
    out_dir = repo_root / "samples"
    generate_all_samples(out_dir)
    print(f"Sample files generated in: {out_dir}")
