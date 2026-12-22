"""Excel (.xlsx) report generator with formatted Matches, Summary, and Scanned & errors sheets."""

from __future__ import annotations

import math
import re
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .models import SearchReport
from .readers import available_format_ids

# Control characters not permitted in Excel XML strings
_ILLEGAL_EXCEL_CHARS_RE = re.compile(r"[\x00-\x08\x0b-\x0c\x0e-\x1f]")

_NAVY_FILL = PatternFill("solid", fgColor="1F4E79")
_SUBHEADER_FILL = PatternFill("solid", fgColor="D9E1F2")
_ZEBRA_FILL = PatternFill("solid", fgColor="F5F8FC")
_TOTAL_FILL = PatternFill("solid", fgColor="E9EDF4")
_WARN_FILL = PatternFill("solid", fgColor="FFF2CC")
_ERROR_FILL = PatternFill("solid", fgColor="FCE4D6")
_OK_FILL = PatternFill("solid", fgColor="E2EFDA")

_HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
_TITLE_FONT = Font(name="Calibri", size=14, bold=True, color="1F4E79")
_SECTION_FONT = Font(name="Calibri", size=12, bold=True, color="1F4E79")
_BOLD_FONT = Font(name="Calibri", size=10, bold=True, color="1F1F1F")
_BODY_FONT = Font(name="Calibri", size=10, color="1F1F1F")
_MUTED_FONT = Font(name="Calibri", size=10, italic=True, color="595959")

_THIN_SIDE = Side(style="thin", color="D0D7E5")
_BORDER = Border(left=_THIN_SIDE, right=_THIN_SIDE, top=_THIN_SIDE, bottom=_THIN_SIDE)


def _clean_cell_text(value: str) -> str:
    """Strip Excel-illegal control characters and prevent accidental formula evaluation."""
    cleaned = _ILLEGAL_EXCEL_CHARS_RE.sub("", value)
    if cleaned.startswith("="):
        cleaned = "'" + cleaned
    return cleaned


def _configure_print_layout(ws) -> None:
    """Set landscape orientation and fit-to-1-page-wide for clean printing and PDF rendering."""
    ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0


def _build_matches_sheet(wb: Workbook, report: SearchReport) -> None:
    """Sheet 1: one row per match (Term, File, Format, Location, Order, Context)."""
    ws = wb.active
    ws.title = "Matches"
    ws.views.sheetView[0].showGridLines = True

    headers = ["Term", "File", "Format", "Location", "Order", "Context"]
    ws.append(headers)

    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.font = _HEADER_FONT
        cell.fill = _NAVY_FILL
        cell.alignment = Alignment(
            horizontal="center" if col_idx in (3, 4, 5) else "left",
            vertical="center",
        )
        cell.border = _BORDER
    ws.row_dimensions[1].height = 24

    if not report.hits:
        ws.append(
            [
                "(No matches)",
                "",
                "",
                "",
                "",
                "No matches were found for the specified terms.",
            ]
        )
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=2, column=col_idx)
            cell.font = _MUTED_FONT
            cell.border = _BORDER
    else:
        for idx, hit in enumerate(report.hits, start=2):
            context_text = _clean_cell_text(hit.context)
            if hit.via_ocr:
                context_text = f"[OCR] {context_text}"
            row_values = [
                _clean_cell_text(hit.term),
                _clean_cell_text(hit.file_rel_path),
                hit.format_label,
                _clean_cell_text(hit.location),
                hit.sort_order,
                context_text,
            ]
            ws.append(row_values)

            is_zebra = idx % 2 == 1
            for col_idx in range(1, len(headers) + 1):
                cell = ws.cell(row=idx, column=col_idx)
                cell.font = _BODY_FONT
                cell.border = _BORDER
                if is_zebra:
                    cell.fill = _ZEBRA_FILL
                if col_idx in (3, 5):
                    cell.alignment = Alignment(horizontal="center", vertical="top")
                elif col_idx == 4:
                    cell.alignment = Alignment(
                        horizontal="left", vertical="top", wrap_text=True
                    )
                else:
                    cell.alignment = Alignment(
                        horizontal="left", vertical="top", wrap_text=True
                    )

            approx_lines = max(1, math.ceil(len(context_text) / 80))
            ws.row_dimensions[idx].height = max(20, min(140, approx_lines * 15 + 6))

    ws.column_dimensions["A"].width = 24
    ws.column_dimensions["B"].width = 34
    ws.column_dimensions["C"].width = 9
    ws.column_dimensions["D"].width = 30
    ws.column_dimensions["E"].width = 10
    ws.column_dimensions["F"].width = 82

    ws.freeze_panes = "A2"
    last_row = max(2, len(report.hits) + 1)
    ws.auto_filter.ref = f"A1:F{last_row}"
    _configure_print_layout(ws)


def _build_summary_sheet(wb: Workbook, report: SearchReport) -> None:
    """Sheet 2: search metadata, hit-count matrix per term per file, and zero-hit terms."""
    ws = wb.create_sheet(title="Summary")
    ws.views.sheetView[0].showGridLines = True

    ws["A1"] = "Term Finder — Search Summary"
    ws["A1"].font = _TITLE_FONT
    ws.row_dimensions[1].height = 28

    finished_str = (report.finished_at or report.started_at).strftime("%Y-%m-%d %H:%M:%S")
    formats_list = (
        ", ".join(f.upper() for f in report.options.enabled_formats)
        if report.options.enabled_formats is not None
        else ", ".join(f.upper() for f in available_format_ids())
    )
    opts_desc = (
        f"Whole word: {'Yes' if report.options.whole_word else 'No'} | "
        f"Case-sensitive: {'Yes' if report.options.case_sensitive else 'No'} | "
        f"Accent-sensitive: {'Yes' if report.options.accent_sensitive else 'No'} | "
        f"OCR: {'Yes' if report.options.enable_ocr else 'No'}"
    )

    metadata_rows = [
        ("Folder scanned", _clean_cell_text(str(report.root_folder))),
        ("Timestamp", finished_str),
        ("Formats included", formats_list),
        ("Files scanned", len(report.files_discovered)),
        ("Total matches", len(report.hits)),
        ("Scanned PDF pages (no text)", len(report.scanned_pages)),
        ("Files with errors", len(report.errors)),
        ("Search options", opts_desc),
    ]

    row_cursor = 3
    for label, value in metadata_rows:
        c_label = ws.cell(row=row_cursor, column=1, value=label)
        c_val = ws.cell(row=row_cursor, column=2, value=value)
        c_label.font = _BOLD_FONT
        c_label.fill = _SUBHEADER_FILL
        c_label.border = _BORDER
        c_val.font = _BODY_FONT
        c_val.border = _BORDER
        c_val.alignment = Alignment(horizontal="left", vertical="center")
        row_cursor += 1

    row_cursor += 1
    ws.cell(row=row_cursor, column=1, value="Matches by term and file").font = _SECTION_FONT
    row_cursor += 1

    matrix_headers = ["File", *[_clean_cell_text(t) for t in report.terms], "Total"]
    for col_idx, header in enumerate(matrix_headers, start=1):
        cell = ws.cell(row=row_cursor, column=col_idx, value=header)
        cell.font = _HEADER_FONT
        cell.fill = _NAVY_FILL
        cell.border = _BORDER
        cell.alignment = Alignment(
            horizontal="left" if col_idx == 1 else "center",
            vertical="center",
            wrap_text=True,
        )
    max_header_len = max((len(t) for t in report.terms), default=10)
    header_lines = max(1, math.ceil(max_header_len / 15))
    ws.row_dimensions[row_cursor].height = max(26, header_lines * 16 + 10)
    row_cursor += 1

    matrix = report.counts_by_file_and_term()
    error_files = {err.file_rel_path for err in report.errors}
    col_totals = {term: 0 for term in report.terms}
    grand_total = 0

    for idx, rel_path in enumerate(report.files_discovered):
        file_counts = matrix.get(rel_path, {})
        row_total = sum(file_counts.get(term, 0) for term in report.terms)
        grand_total += row_total

        display_name = _clean_cell_text(rel_path)
        if rel_path in error_files:
            display_name = f"{display_name} [error]"

        name_cell = ws.cell(row=row_cursor, column=1, value=display_name)
        name_cell.font = _BODY_FONT
        name_cell.border = _BORDER
        if rel_path in error_files:
            name_cell.fill = _ERROR_FILL
        elif idx % 2 == 1:
            name_cell.fill = _ZEBRA_FILL

        for t_idx, term in enumerate(report.terms, start=2):
            count = file_counts.get(term, 0)
            col_totals[term] += count
            cell = ws.cell(row=row_cursor, column=t_idx, value=count)
            cell.font = _BOLD_FONT if count > 0 else _BODY_FONT
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = _BORDER
            if rel_path in error_files:
                cell.fill = _ERROR_FILL
            elif idx % 2 == 1:
                cell.fill = _ZEBRA_FILL

        total_cell = ws.cell(
            row=row_cursor, column=len(report.terms) + 2, value=row_total
        )
        total_cell.font = _BOLD_FONT
        total_cell.alignment = Alignment(horizontal="center", vertical="center")
        total_cell.border = _BORDER
        total_cell.fill = _TOTAL_FILL
        row_cursor += 1

    # TOTAL row
    total_label = ws.cell(row=row_cursor, column=1, value="TOTAL")
    total_label.font = _BOLD_FONT
    total_label.fill = _TOTAL_FILL
    total_label.border = _BORDER
    for t_idx, term in enumerate(report.terms, start=2):
        cell = ws.cell(row=row_cursor, column=t_idx, value=col_totals[term])
        cell.font = _BOLD_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.fill = _TOTAL_FILL
        cell.border = _BORDER
    grand_cell = ws.cell(
        row=row_cursor, column=len(report.terms) + 2, value=grand_total
    )
    grand_cell.font = _BOLD_FONT
    grand_cell.alignment = Alignment(horizontal="center", vertical="center")
    grand_cell.fill = _TOTAL_FILL
    grand_cell.border = _BORDER
    row_cursor += 2

    # Section: Terms with zero matches
    ws.cell(row=row_cursor, column=1, value="Terms with zero matches").font = _SECTION_FONT
    row_cursor += 1

    zero_terms = report.zero_hit_terms()
    if not zero_terms:
        cell = ws.cell(
            row=row_cursor,
            column=1,
            value="All searched terms had at least one match.",
        )
        cell.font = _BODY_FONT
        cell.fill = _OK_FILL
        cell.border = _BORDER
    else:
        for term in zero_terms:
            cell = ws.cell(row=row_cursor, column=1, value=_clean_cell_text(term))
            cell.font = _BODY_FONT
            cell.fill = _WARN_FILL
            cell.border = _BORDER
            row_cursor += 1

    ws.column_dimensions["A"].width = 40
    for col_idx in range(2, len(report.terms) + 3):
        col_letter = get_column_letter(col_idx)
        ws.column_dimensions[col_letter].width = 18

    _configure_print_layout(ws)


def _build_issues_sheet(wb: Workbook, report: SearchReport) -> None:
    """Sheet 3: scanned PDF pages without text and encrypted/corrupt/unreadable files."""
    ws = wb.create_sheet(title="Scanned & errors")
    ws.views.sheetView[0].showGridLines = True

    row_cursor = 1
    ws.cell(
        row=row_cursor,
        column=1,
        value="Files with errors (encrypted, corrupt, or unreadable)",
    ).font = _SECTION_FONT
    row_cursor += 1

    err_headers = ["File", "Error type", "Detail"]
    for col_idx, header in enumerate(err_headers, start=1):
        cell = ws.cell(row=row_cursor, column=col_idx, value=header)
        cell.font = _HEADER_FONT
        cell.fill = _NAVY_FILL
        cell.border = _BORDER
    ws.row_dimensions[row_cursor].height = 22
    row_cursor += 1

    if not report.errors:
        cell = ws.cell(
            row=row_cursor,
            column=1,
            value="No encrypted or corrupt files were encountered.",
        )
        cell.font = _MUTED_FONT
        cell.fill = _OK_FILL
        cell.border = _BORDER
        row_cursor += 2
    else:
        for err in report.errors:
            values = [
                _clean_cell_text(err.file_rel_path),
                _clean_cell_text(err.error_type),
                _clean_cell_text(err.detail),
            ]
            for col_idx, val in enumerate(values, start=1):
                cell = ws.cell(row=row_cursor, column=col_idx, value=val)
                cell.font = _BODY_FONT
                cell.fill = _ERROR_FILL
                cell.border = _BORDER
                cell.alignment = Alignment(
                    horizontal="left", vertical="top", wrap_text=True
                )
            row_cursor += 1
        row_cursor += 1

    ws.cell(
        row=row_cursor,
        column=1,
        value="Pages without text layer (scanned)",
    ).font = _SECTION_FONT
    row_cursor += 1

    scan_headers = ["File", "Location", "Status"]
    for col_idx, header in enumerate(scan_headers, start=1):
        cell = ws.cell(row=row_cursor, column=col_idx, value=header)
        cell.font = _HEADER_FONT
        cell.fill = _NAVY_FILL
        cell.border = _BORDER
        cell.alignment = Alignment(
            horizontal="center" if col_idx == 2 else "left", vertical="center"
        )
    ws.row_dimensions[row_cursor].height = 22
    row_cursor += 1

    if not report.scanned_pages:
        cell = ws.cell(
            row=row_cursor,
            column=1,
            value="No scanned pages without text were detected.",
        )
        cell.font = _MUTED_FONT
        cell.fill = _OK_FILL
        cell.border = _BORDER
    else:
        for sp in report.scanned_pages:
            values = [
                _clean_cell_text(sp.file_rel_path),
                f"p. {sp.page}",
                _clean_cell_text(sp.status),
            ]
            for col_idx, val in enumerate(values, start=1):
                cell = ws.cell(row=row_cursor, column=col_idx, value=val)
                cell.font = _BODY_FONT
                cell.fill = _WARN_FILL
                cell.border = _BORDER
                cell.alignment = Alignment(
                    horizontal="center" if col_idx == 2 else "left",
                    vertical="center",
                )
            row_cursor += 1

    ws.column_dimensions["A"].width = 42
    ws.column_dimensions["B"].width = 24
    ws.column_dimensions["C"].width = 64

    _configure_print_layout(ws)


def write_excel_report(report: SearchReport, output_path: str | Path) -> Path:
    """Write the complete search report to an `.xlsx` workbook."""
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    wb = Workbook()
    wb.properties.creator = "Term Finder"
    _build_matches_sheet(wb, report)
    _build_summary_sheet(wb, report)
    _build_issues_sheet(wb, report)
    wb.save(target)
    return target
