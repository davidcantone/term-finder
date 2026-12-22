"""Parallel multi-format document search engine."""

from __future__ import annotations

import os
import threading
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

from .models import (
    FileError,
    FileSearchResult,
    ProgressCallback,
    SearchOptions,
    SearchReport,
)
from .ocr import check_ocr_availability
from .readers import get_reader_by_id, get_reader_for_path
from .text_utils import compile_terms


def discover_supported_files(
    root_folder: Path, enabled_formats: tuple[str, ...] | None = None
) -> list[tuple[Path, str]]:
    """Recursively discover all supported files under `root_folder`.

    Returns a sorted list of `(file_path, format_id)` tuples.
    """
    root = Path(root_folder)
    if not root.exists() or not root.is_dir():
        raise FileNotFoundError(f"Folder does not exist or is not a directory: {root}")

    found: list[tuple[Path, str]] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            d for d in dirnames if not d.startswith(".") and d != "__MACOSX"
        )
        for name in filenames:
            # Skip hidden files, macOS resource forks, and Word temporary lock files (~$...)
            if name.startswith("._") or name.startswith(".") or name.startswith("~$"):
                continue
            candidate = Path(dirpath) / name
            reader = get_reader_for_path(candidate, enabled_formats=enabled_formats)
            if reader is not None:
                found.append((candidate, reader.format_id))

    found.sort(key=lambda item: item[0].relative_to(root).as_posix().casefold())
    return found


def _search_single_file(
    file_path_str: str,
    rel_path: str,
    format_id: str,
    terms: list[str],
    options: SearchOptions,
    tesseract_path: str | None,
    ocr_languages: str,
) -> FileSearchResult:
    """Scan a single file with its registered reader. Top-level for multiprocessing."""
    reader = get_reader_by_id(format_id)
    if reader is None:
        return FileSearchResult(
            file_rel_path=rel_path,
            error=FileError(
                file_rel_path=rel_path,
                error_type="Unsupported format",
                detail=f"No reader registered for format '{format_id}'.",
            ),
        )

    compiled_terms = compile_terms(
        terms,
        whole_word=options.whole_word,
        case_sensitive=options.case_sensitive,
        accent_sensitive=options.accent_sensitive,
    )
    return reader.search_file(
        Path(file_path_str),
        rel_path,
        compiled_terms,
        options,
        tesseract_path=tesseract_path,
        ocr_languages=ocr_languages,
    )


def search_folder(
    root_folder: str | Path,
    terms: list[str],
    options: SearchOptions | None = None,
    *,
    progress_callback: ProgressCallback | None = None,
    cancel_event: threading.Event | None = None,
) -> SearchReport:
    """Search all enabled document formats under `root_folder` for `terms`."""
    opts = options or SearchOptions()
    root = Path(root_folder).resolve()
    discovered = discover_supported_files(root, enabled_formats=opts.enabled_formats)
    rel_paths = [p.relative_to(root).as_posix() for p, _ in discovered]

    report = SearchReport(
        root_folder=root,
        terms=list(terms),
        options=opts,
        files_discovered=rel_paths,
        started_at=datetime.now(),
    )

    total = len(discovered)
    if total == 0:
        report.finished_at = datetime.now()
        if progress_callback:
            progress_callback(0, 0, "")
        return report

    tesseract_path: str | None = None
    ocr_languages = opts.ocr_languages
    if opts.enable_ocr:
        ocr_info = check_ocr_availability(opts.ocr_languages)
        if ocr_info.available and ocr_info.tesseract_path:
            tesseract_path = ocr_info.tesseract_path
            ocr_languages = ocr_info.resolved_languages or opts.ocr_languages

    workers = opts.workers if opts.workers is not None else min(os.cpu_count() or 4, 8)
    workers = max(1, min(workers, total))

    def _merge_result(file_result: FileSearchResult) -> None:
        report.total_units_processed += file_result.units_processed
        report.hits.extend(file_result.hits)
        report.scanned_pages.extend(file_result.scanned_pages)
        if file_result.error is not None:
            report.errors.append(file_result.error)

    completed = 0
    if workers == 1 or total <= 2:
        for (file_path, format_id), rel_path in zip(discovered, rel_paths):
            if cancel_event is not None and cancel_event.is_set():
                report.cancelled = True
                break
            file_result = _search_single_file(
                str(file_path),
                rel_path,
                format_id,
                report.terms,
                opts,
                tesseract_path,
                ocr_languages,
            )
            _merge_result(file_result)
            completed += 1
            if progress_callback:
                progress_callback(completed, total, rel_path)
    else:
        with ProcessPoolExecutor(max_workers=workers) as executor:
            future_to_rel = {
                executor.submit(
                    _search_single_file,
                    str(file_path),
                    rel_path,
                    format_id,
                    report.terms,
                    opts,
                    tesseract_path,
                    ocr_languages,
                ): rel_path
                for (file_path, format_id), rel_path in zip(discovered, rel_paths)
            }
            for future in as_completed(future_to_rel):
                rel_path = future_to_rel[future]
                if cancel_event is not None and cancel_event.is_set():
                    report.cancelled = True
                    for pending in future_to_rel:
                        pending.cancel()
                    break
                try:
                    file_result = future.result()
                except Exception as exc:  # noqa: BLE001
                    file_result = FileSearchResult(
                        file_rel_path=rel_path,
                        error=FileError(
                            file_rel_path=rel_path,
                            error_type="Internal processing error",
                            detail=str(exc),
                        ),
                    )
                _merge_result(file_result)
                completed += 1
                if progress_callback:
                    progress_callback(completed, total, rel_path)

    # Deterministic ordering regardless of parallel completion order
    term_order = {term: idx for idx, term in enumerate(report.terms)}
    report.hits.sort(
        key=lambda h: (
            h.file_rel_path.casefold(),
            h.sort_order,
            term_order.get(h.term, 999999),
        )
    )
    report.scanned_pages.sort(key=lambda s: (s.file_rel_path.casefold(), s.page))
    report.errors.sort(key=lambda e: e.file_rel_path.casefold())
    report.finished_at = datetime.now()
    return report
