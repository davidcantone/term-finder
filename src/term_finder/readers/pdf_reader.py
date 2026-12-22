"""PDF format reader using PyMuPDF with scanned-page detection and optional offline OCR."""

from __future__ import annotations

from pathlib import Path

import pymupdf

from ..models import (
    FileError,
    FileSearchResult,
    ScannedPage,
    SearchHit,
    SearchOptions,
)
from ..ocr import ocr_image_bytes
from ..text_utils import CompiledTerm, find_matches_in_text_block
from .base import FormatReader


class PdfReader(FormatReader):
    """Reads PDF documents page by page, reporting locations as `p. N`."""

    format_id = "pdf"
    display_name = "PDF (.pdf)"
    short_label = "PDF"
    extensions = (".pdf",)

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
            if path.stat().st_size == 0:
                result.error = FileError(
                    file_rel_path=rel_path,
                    error_type="Corrupt or empty PDF",
                    detail="The file is empty (0 bytes).",
                )
                return result
        except OSError as exc:
            result.error = FileError(
                file_rel_path=rel_path,
                error_type="Read error",
                detail=str(exc),
            )
            return result

        doc: pymupdf.Document | None = None
        try:
            doc = pymupdf.open(str(path))
            if doc.needs_pass:
                # Some PDFs restrict printing/copying but have an empty user password
                if not doc.authenticate(""):
                    result.error = FileError(
                        file_rel_path=rel_path,
                        error_type="Encrypted PDF",
                        detail="The document is password-protected and could not be opened.",
                    )
                    return result

            page_count = len(doc)
            result.units_processed = page_count
            if page_count == 0:
                result.error = FileError(
                    file_rel_path=rel_path,
                    error_type="Empty PDF",
                    detail="The document contains zero pages.",
                )
                return result

            for page_index in range(page_count):
                page_num = page_index + 1
                try:
                    page = doc.load_page(page_index)
                    raw_text = page.get_text("text") or ""
                except Exception as exc:  # noqa: BLE001
                    result.error = FileError(
                        file_rel_path=rel_path,
                        error_type="Partially corrupt PDF",
                        detail=f"Failed reading page {page_num}: {exc}",
                    )
                    continue

                if not raw_text.strip():
                    if options.enable_ocr and tesseract_path:
                        try:
                            pix = page.get_pixmap(dpi=250)
                            ocr_text = ocr_image_bytes(
                                pix.tobytes("png"),
                                tesseract_path=tesseract_path,
                                languages=ocr_languages,
                            )
                        except Exception:  # noqa: BLE001
                            ocr_text = ""

                        if ocr_text.strip():
                            result.scanned_pages.append(
                                ScannedPage(
                                    file_rel_path=rel_path,
                                    page=page_num,
                                    status="page without text (scanned) — OCR applied",
                                )
                            )
                            matches = find_matches_in_text_block(
                                ocr_text,
                                compiled_terms,
                                case_sensitive=options.case_sensitive,
                                accent_sensitive=options.accent_sensitive,
                                snippet_radius=options.snippet_radius,
                            )
                            for term, snippet in matches:
                                result.hits.append(
                                    SearchHit(
                                        term=term,
                                        file_rel_path=rel_path,
                                        location=f"p. {page_num}",
                                        sort_order=page_num,
                                        context=snippet,
                                        format_label=self.short_label,
                                        via_ocr=True,
                                    )
                                )
                        else:
                            result.scanned_pages.append(
                                ScannedPage(
                                    file_rel_path=rel_path,
                                    page=page_num,
                                    status="page without text (scanned)",
                                )
                            )
                    else:
                        result.scanned_pages.append(
                            ScannedPage(
                                file_rel_path=rel_path,
                                page=page_num,
                                status="page without text (scanned)",
                            )
                        )
                    continue

                matches = find_matches_in_text_block(
                    raw_text,
                    compiled_terms,
                    case_sensitive=options.case_sensitive,
                    accent_sensitive=options.accent_sensitive,
                    snippet_radius=options.snippet_radius,
                )
                for term, snippet in matches:
                    result.hits.append(
                        SearchHit(
                            term=term,
                            file_rel_path=rel_path,
                            location=f"p. {page_num}",
                            sort_order=page_num,
                            context=snippet,
                            format_label=self.short_label,
                            via_ocr=False,
                        )
                    )

        except pymupdf.FileDataError as exc:
            result.error = FileError(
                file_rel_path=rel_path,
                error_type="Corrupt or unreadable PDF",
                detail=str(exc) or "Invalid PDF structure or corrupt file.",
            )
        except Exception as exc:  # noqa: BLE001
            result.error = FileError(
                file_rel_path=rel_path,
                error_type="Corrupt or unreadable PDF",
                detail=str(exc),
            )
        finally:
            if doc is not None:
                try:
                    doc.close()
                except Exception:  # noqa: BLE001
                    pass

        return result
