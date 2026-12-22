"""Command-line interface (CLI) and cross-platform file-open helper."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Sequence

from . import __version__
from .excel_report import write_excel_report
from .models import SearchOptions
from .ocr import check_ocr_availability
from .readers import available_format_ids
from .searcher import search_folder
from .text_utils import load_terms_file, parse_terms_text


def default_output_path(folder: Path) -> Path:
    """Return a default timestamped Excel output path inside `folder`."""
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return folder / f"term_finder_results_{stamp}.xlsx"


def open_file_in_os(path: str | Path) -> bool:
    """Open a file using the default application on macOS, Windows, or Linux."""
    target = str(Path(path).resolve())
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", target])
            return True
        if sys.platform.startswith("win"):
            os.startfile(target)  # type: ignore[attr-defined]
            return True
        subprocess.Popen(
            ["xdg-open", target],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return True
    except OSError:
        return False


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser."""
    format_choices = list(available_format_ids())
    parser = argparse.ArgumentParser(
        prog="term-finder",
        description=(
            "Search a folder of documents (PDF, DOCX, XLSX, WebVTT, Markdown, HTML) "
            "100%% offline and export matches to an Excel (.xlsx) report."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    parser.add_argument(
        "--gui",
        action="store_true",
        help="Launch the graphical interface (default when called with no arguments).",
    )
    parser.add_argument(
        "-f",
        "--folder",
        type=Path,
        help="Root folder containing documents to search (includes subfolders).",
    )
    parser.add_argument(
        "-t",
        "--terms",
        nargs="+",
        default=[],
        help="One or more search terms or phrases.",
    )
    parser.add_argument(
        "--terms-file",
        type=Path,
        help="Path to a .txt file with search terms (one per line).",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help="Output Excel (.xlsx) file path. Defaults to a timestamped file in --folder.",
    )
    parser.add_argument(
        "--formats",
        nargs="+",
        choices=format_choices,
        default=None,
        help=f"Document formats to include (default: all: {', '.join(format_choices)}).",
    )
    parser.add_argument(
        "--whole-word",
        action="store_true",
        help="Match whole words only.",
    )
    parser.add_argument(
        "--case-sensitive",
        action="store_true",
        help="Match letter case strictly (case-insensitive by default).",
    )
    parser.add_argument(
        "--accent-sensitive",
        action="store_true",
        help="Match diacritics/accents strictly (accent-insensitive by default).",
    )
    parser.add_argument(
        "--ocr",
        action="store_true",
        help="Run local offline OCR (Tesseract) on scanned PDF pages without text.",
    )
    parser.add_argument(
        "--ocr-languages",
        default="eng+spa",
        help="Tesseract language codes for OCR (default: eng+spa).",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=None,
        help="Number of parallel worker processes (automatic by default).",
    )
    parser.add_argument(
        "--open",
        dest="open_file",
        action="store_true",
        default=None,
        help="Open the Excel report automatically when finished.",
    )
    parser.add_argument(
        "--no-open",
        dest="open_file",
        action="store_false",
        help="Do not open the Excel report automatically when finished.",
    )
    return parser


def run_cli(argv: Sequence[str] | None = None) -> int:
    """Execute the CLI and return the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.folder is None:
        parser.error("Please provide a folder with --folder / -f (or launch with --gui).")

    folder: Path = args.folder.expanduser().resolve()
    if not folder.exists() or not folder.is_dir():
        print(f"Error: folder does not exist or is not a directory: {folder}", file=sys.stderr)
        return 2

    raw_terms: list[str] = []
    if args.terms_file is not None:
        terms_file = args.terms_file.expanduser().resolve()
        if not terms_file.exists():
            print(f"Error: terms file not found: {terms_file}", file=sys.stderr)
            return 2
        raw_terms.extend(load_terms_file(terms_file))
    if args.terms:
        raw_terms.extend(args.terms)

    terms = parse_terms_text("\n".join(raw_terms))
    if not terms:
        print(
            "Error: provide at least one term via --terms or --terms-file.",
            file=sys.stderr,
        )
        return 2

    if args.ocr:
        ocr_status = check_ocr_availability(args.ocr_languages)
        print(f"[OCR] {ocr_status.message}")

    options = SearchOptions(
        whole_word=args.whole_word,
        case_sensitive=args.case_sensitive,
        accent_sensitive=args.accent_sensitive,
        enable_ocr=args.ocr,
        ocr_languages=args.ocr_languages,
        workers=args.workers,
        enabled_formats=tuple(args.formats) if args.formats else None,
    )

    def _on_progress(done: int, total: int, current_file: str) -> None:
        if total == 0:
            print("No matching document files found in the selected folder.")
            return
        pct = int((done / total) * 100)
        print(f"[{done}/{total} - {pct:3d}%] {current_file}", flush=True)

    print(f"Searching for {len(terms)} term(s) in: {folder}")
    report = search_folder(folder, terms, options, progress_callback=_on_progress)

    output_path = (
        args.output.expanduser().resolve()
        if args.output is not None
        else default_output_path(folder)
    )
    if output_path.suffix.lower() != ".xlsx":
        output_path = output_path.with_suffix(".xlsx")

    saved_path = write_excel_report(report, output_path)

    print("\n--- Summary ---")
    print(f"Files scanned:               {len(report.files_discovered)}")
    print(f"Matches found:               {len(report.hits)}")
    print(f"Scanned PDF pages (no text): {len(report.scanned_pages)}")
    print(f"Files with errors:           {len(report.errors)}")
    zero = report.zero_hit_terms()
    if zero:
        print(f"Terms with zero matches:     {', '.join(zero)}")
    print(f"Excel report saved to:       {saved_path}")

    should_open = (
        args.open_file
        if args.open_file is not None
        else (sys.platform in ("darwin", "win32"))
    )
    if should_open:
        open_file_in_os(saved_path)

    return 0
