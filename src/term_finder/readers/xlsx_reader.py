"""Excel (.xlsx) format reader covering all sheets (including hidden) and cached formula values."""

from __future__ import annotations

import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from openpyxl.utils.exceptions import InvalidFileException

from ..models import FileError, FileSearchResult, SearchHit, SearchOptions
from ..text_utils import CompiledTerm, find_matches_in_text_block
from .base import FormatReader

# OLE2 Compound Binary File header used by encrypted/password-protected .xlsx files
_OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_REPORT_SHEETS = ["Matches", "Summary", "Scanned & errors"]


def _is_term_finder_report(wb) -> bool:
    """Return True if `wb` is trivially identifiable as a Term Finder output report."""
    if wb.sheetnames != _REPORT_SHEETS:
        return False
    creator = getattr(getattr(wb, "properties", None), "creator", None)
    if creator == "Term Finder":
        return True
    try:
        summary_ws = wb["Summary"]
        for row in summary_ws.iter_rows(min_row=1, max_row=1, min_col=1, max_col=1, values_only=True):
            first_val = row[0] if row else None
            if isinstance(first_val, str) and first_val.startswith("Term Finder"):
                return True
    except Exception:  # noqa: BLE001
        return False
    return False


class XlsxReader(FormatReader):
    """Reads Microsoft Excel `.xlsx` workbooks across all sheets (including hidden) using cached formula values."""

    format_id = "xlsx"
    display_name = "Excel (.xlsx)"
    short_label = "XLSX"
    extensions = (".xlsx",)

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
            size = path.stat().st_size
            if size == 0:
                result.error = FileError(
                    file_rel_path=rel_path,
                    error_type="Corrupt or empty XLSX",
                    detail="The file is empty (0 bytes).",
                )
                return result
            with path.open("rb") as fh:
                header = fh.read(8)
        except OSError as exc:
            result.error = FileError(
                file_rel_path=rel_path,
                error_type="Read error",
                detail=str(exc),
            )
            return result

        if header == _OLE2_MAGIC:
            result.error = FileError(
                file_rel_path=rel_path,
                error_type="Password-protected XLSX",
                detail="File is encrypted/password-protected and cannot be opened without a password.",
            )
            return result

        wb = None
        try:
            wb = load_workbook(filename=path, read_only=True, data_only=True)

            if _is_term_finder_report(wb):
                return result

            cell_order = 0
            for sheet_name in wb.sheetnames:
                ws = wb[sheet_name]
                for row_idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
                    for col_idx, value in enumerate(row, start=1):
                        if value is None:
                            continue
                        raw_text = value if isinstance(value, str) else str(value)
                        if not raw_text.strip():
                            continue

                        cell_order += 1
                        result.units_processed += 1

                        matches = find_matches_in_text_block(
                            raw_text,
                            compiled_terms,
                            case_sensitive=options.case_sensitive,
                            accent_sensitive=options.accent_sensitive,
                            snippet_radius=options.snippet_radius,
                        )
                        if matches:
                            coord = f"{get_column_letter(col_idx)}{row_idx}"
                            location = f"sheet '{sheet_name}', cell {coord}"
                            for term, snippet in matches:
                                result.hits.append(
                                    SearchHit(
                                        term=term,
                                        file_rel_path=rel_path,
                                        location=location,
                                        sort_order=cell_order,
                                        context=snippet,
                                        format_label=self.short_label,
                                    )
                                )
        except (zipfile.BadZipFile, InvalidFileException, ET.ParseError, KeyError, ValueError) as exc:
            result.error = FileError(
                file_rel_path=rel_path,
                error_type="Corrupt or unreadable XLSX",
                detail=str(exc) or "Could not open .xlsx workbook.",
            )
            return result
        except Exception as exc:  # noqa: BLE001
            result.error = FileError(
                file_rel_path=rel_path,
                error_type="Unreadable XLSX",
                detail=str(exc),
            )
            return result
        finally:
            if wb is not None:
                try:
                    wb.close()
                except Exception:  # noqa: BLE001
                    pass

        return result
