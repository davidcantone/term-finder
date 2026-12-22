"""Word (.docx) format reader covering body paragraphs, tables, headers/footers, and footnotes."""

from __future__ import annotations

import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from docx import Document
from docx.opc.exceptions import PackageNotFoundError

from ..models import FileError, FileSearchResult, SearchHit, SearchOptions
from ..text_utils import CompiledTerm, find_matches_in_text_block
from .base import FormatReader

_W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _extract_xml_notes(
    path: Path, member_name: str, tag_name: str, label_prefix: str
) -> list[tuple[str, int, str]]:
    """Extract footnotes or endnotes directly from the .docx ZIP archive XML."""
    notes: list[tuple[str, int, str]] = []
    try:
        with zipfile.ZipFile(path, "r") as zf:
            if member_name not in zf.namelist():
                return notes
            xml_bytes = zf.read(member_name)
    except (OSError, zipfile.BadZipFile):
        return notes

    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return notes

    for idx, note_el in enumerate(root.findall(f"{_W_NS}{tag_name}"), start=1):
        # Skip Word's internal separator and continuationSeparator entries
        note_type = note_el.attrib.get(f"{_W_NS}type", "")
        if note_type in ("separator", "continuationSeparator"):
            continue
        raw_id = note_el.attrib.get(f"{_W_NS}id")
        try:
            note_num = int(raw_id) if raw_id is not None else idx
        except ValueError:
            note_num = idx
        if note_num <= 0:
            continue

        texts = [t.text for t in note_el.iter(f"{_W_NS}t") if t.text]
        combined = "".join(texts).strip()
        if combined:
            notes.append((f"{label_prefix} {note_num}", note_num, combined))

    return notes


def _collect_table_blocks(table, table_label: str, base_order: int) -> list[tuple[str, int, str]]:
    """Collect cell text from a Word table (including nested tables)."""
    blocks: list[tuple[str, int, str]] = []
    seen_cells: set[int] = set()

    for r_idx, row in enumerate(table.rows, start=1):
        for c_idx, cell in enumerate(row.cells, start=1):
            # Merged cells share the same underlying XML element; avoid duplicate hits
            cell_id = id(cell._tc)
            if cell_id in seen_cells:
                continue
            seen_cells.add(cell_id)

            cell_text = "\n".join(p.text for p in cell.paragraphs if p.text.strip())
            if cell_text.strip():
                loc = f"{table_label} (row {r_idx}, col {c_idx})"
                blocks.append((loc, base_order + r_idx * 100 + c_idx, cell_text))

            for nested_idx, nested_table in enumerate(cell.tables, start=1):
                blocks.extend(
                    _collect_table_blocks(
                        nested_table,
                        f"{table_label}.{nested_idx}",
                        base_order + r_idx * 100 + c_idx,
                    )
                )

    return blocks


class DocxReader(FormatReader):
    """Reads Microsoft Word `.docx` files: paragraphs (`para. N`), tables, headers/footers, and footnotes."""

    format_id = "docx"
    display_name = "Word (.docx)"
    short_label = "DOCX"
    extensions = (".docx",)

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
                    error_type="Corrupt or empty DOCX",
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

        try:
            doc = Document(str(path))
        except (PackageNotFoundError, zipfile.BadZipFile) as exc:
            result.error = FileError(
                file_rel_path=rel_path,
                error_type="Corrupt or encrypted DOCX",
                detail=str(exc) or "Could not open .docx archive (corrupt or password-protected).",
            )
            return result
        except Exception as exc:  # noqa: BLE001
            result.error = FileError(
                file_rel_path=rel_path,
                error_type="Unreadable DOCX",
                detail=str(exc),
            )
            return result

        blocks: list[tuple[str, int, str]] = []

        # 1. Body paragraphs (1-indexed)
        for p_idx, para in enumerate(doc.paragraphs, start=1):
            if para.text and para.text.strip():
                blocks.append((f"para. {p_idx}", p_idx, para.text))

        # 2. Body tables
        for t_idx, table in enumerate(doc.tables, start=1):
            blocks.extend(_collect_table_blocks(table, f"table {t_idx}", 100_000 + t_idx * 10_000))

        # 3. Section headers and footers (deduplicated when linked to previous)
        seen_hf_text: set[tuple[str, str]] = set()
        for s_idx, section in enumerate(doc.sections, start=1):
            hf_entries = [
                ("header", section.header, 500_000 + s_idx * 10),
                ("first-page header", section.first_page_header, 500_000 + s_idx * 10 + 1),
                ("footer", section.footer, 600_000 + s_idx * 10),
                ("first-page footer", section.first_page_footer, 600_000 + s_idx * 10 + 1),
            ]
            for kind, hf_obj, order_val in hf_entries:
                if hf_obj is None:
                    continue
                if s_idx > 1 and hf_obj.is_linked_to_previous:
                    continue
                hf_parts = [p.text for p in hf_obj.paragraphs if p.text.strip()]
                for tbl in hf_obj.tables:
                    for row in tbl.rows:
                        for cell in row.cells:
                            if cell.text.strip():
                                hf_parts.append(cell.text.strip())
                combined = "\n".join(hf_parts).strip()
                if combined and (kind, combined) not in seen_hf_text:
                    seen_hf_text.add((kind, combined))
                    blocks.append((f"{kind} (sec. {s_idx})", order_val, combined))

        # 4. Footnotes and endnotes (from word/footnotes.xml and word/endnotes.xml)
        for loc, note_num, note_text in _extract_xml_notes(
            path, "word/footnotes.xml", "footnote", "footnote"
        ):
            blocks.append((loc, 700_000 + note_num, note_text))

        for loc, note_num, note_text in _extract_xml_notes(
            path, "word/endnotes.xml", "endnote", "endnote"
        ):
            blocks.append((loc, 800_000 + note_num, note_text))

        result.units_processed = len(blocks)

        for location, sort_order, raw_text in blocks:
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
                        location=location,
                        sort_order=sort_order,
                        context=snippet,
                        format_label=self.short_label,
                    )
                )

        return result
