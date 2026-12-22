"""Cross-platform Tkinter graphical interface for Term Finder (100% offline)."""

from __future__ import annotations

import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import __version__
from .cli import default_output_path, open_file_in_os
from .excel_report import write_excel_report
from .models import SearchOptions, SearchReport
from .ocr import check_ocr_availability
from .readers import available_readers
from .searcher import search_folder
from .text_utils import load_terms_file, parse_terms_text


def select_ui_font_and_theme(
    platform: str, available_themes: tuple[str, ...] | list[str]
) -> tuple[str, str]:
    """Select the most natural font family and ttk theme for macOS, Windows, or Linux."""
    if platform == "darwin":
        font_family = "Helvetica Neue"
        preferred_themes = ("aqua", "clam", "default")
    elif platform.startswith("win"):
        font_family = "Segoe UI"
        preferred_themes = ("vista", "xpnative", "winnative", "clam", "default")
    else:
        font_family = "DejaVu Sans"
        preferred_themes = ("clam", "alt", "default")

    chosen_theme = available_themes[0] if available_themes else "default"
    for candidate in preferred_themes:
        if candidate in available_themes:
            chosen_theme = candidate
            break
    return font_family, chosen_theme


class TermFinderApp:
    """Main desktop window for Term Finder."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(f"Term Finder v{__version__} — 100% Offline")
        self.root.geometry("880x880")
        self.root.minsize(760, 760)

        self._ocr_info = check_ocr_availability()
        self._cancel_event: threading.Event | None = None
        self._worker_thread: threading.Thread | None = None
        self._last_excel_path: Path | None = None

        self.folder_var = tk.StringVar()
        self.output_var = tk.StringVar()
        self.whole_word_var = tk.BooleanVar(value=False)
        self.strict_case_accents_var = tk.BooleanVar(value=False)
        self.enable_ocr_var = tk.BooleanVar(value=False)
        self.auto_open_var = tk.BooleanVar(value=True)
        self.status_var = tk.StringVar(
            value="Ready. Choose a folder and enter terms to search."
        )
        self.progress_var = tk.DoubleVar(value=0.0)

        self.format_vars: dict[str, tk.BooleanVar] = {
            reader.format_id: tk.BooleanVar(value=True)
            for reader in available_readers()
        }

        self._configure_styles()
        self._build_ui()

    def _configure_styles(self) -> None:
        style = ttk.Style(self.root)
        font_family, chosen_theme = select_ui_font_and_theme(
            sys.platform, style.theme_names()
        )
        self._font_family = font_family
        style.theme_use(chosen_theme)

        style.configure(
            "Title.TLabel", font=(font_family, 17, "bold"), foreground="#1F4E79"
        )
        style.configure("Subtitle.TLabel", font=(font_family, 10), foreground="#4A5568")
        style.configure(
            "Section.TLabelframe.Label",
            font=(font_family, 11, "bold"),
            foreground="#1F4E79",
        )
        style.configure("Muted.TLabel", font=(font_family, 9), foreground="#5A6577")
        style.configure("Status.TLabel", font=(font_family, 10), foreground="#1F2937")
        style.configure(
            "Primary.TButton", font=(font_family, 11, "bold"), padding=(14, 7)
        )

    def _build_ui(self) -> None:
        container = ttk.Frame(self.root, padding=16)
        container.pack(fill=tk.BOTH, expand=True)

        # Header
        header = ttk.Frame(container)
        header.pack(fill=tk.X, pady=(0, 10))
        ttk.Label(header, text="Term Finder", style="Title.TLabel").pack(anchor=tk.W)
        ttk.Label(
            header,
            text="100% local document search on your computer — no internet, no uploads, no telemetry.",
            style="Subtitle.TLabel",
        ).pack(anchor=tk.W, pady=(2, 0))

        # Step 1: Folder & formats
        folder_frame = ttk.LabelFrame(
            container,
            text="1. Document folder and file formats",
            padding=10,
            style="Section.TLabelframe",
        )
        folder_frame.pack(fill=tk.X, pady=(0, 10))

        folder_row = ttk.Frame(folder_frame)
        folder_row.pack(fill=tk.X)
        self.folder_entry = ttk.Entry(folder_row, textvariable=self.folder_var)
        self.folder_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        self.choose_folder_btn = ttk.Button(
            folder_row, text="Choose folder…", command=self._choose_folder
        )
        self.choose_folder_btn.pack(side=tk.RIGHT)
        ttk.Label(
            folder_frame,
            text="Automatically searches the selected folder and all subfolders.",
            style="Muted.TLabel",
        ).pack(anchor=tk.W, pady=(4, 6))

        formats_row = ttk.Frame(folder_frame)
        formats_row.pack(fill=tk.X)
        ttk.Label(formats_row, text="Include formats:").grid(
            row=0, column=0, sticky=tk.W, padx=(0, 12), pady=2
        )
        self.format_checkbuttons: list[ttk.Checkbutton] = []
        cols_per_row = 3
        for idx, reader in enumerate(available_readers()):
            chk = ttk.Checkbutton(
                formats_row,
                text=reader.display_name,
                variable=self.format_vars[reader.format_id],
            )
            chk.grid(
                row=idx // cols_per_row,
                column=(idx % cols_per_row) + 1,
                sticky=tk.W,
                padx=(0, 18),
                pady=2,
            )
            self.format_checkbuttons.append(chk)

        # Step 2: Terms
        terms_frame = ttk.LabelFrame(
            container,
            text="2. Terms or phrases to search (one per line)",
            padding=10,
            style="Section.TLabelframe",
        )
        terms_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 10))

        terms_toolbar = ttk.Frame(terms_frame)
        terms_toolbar.pack(fill=tk.X, pady=(0, 6))
        ttk.Label(
            terms_toolbar,
            text="Case- and accent-insensitive by default; matches phrases wrapped across line breaks or cues.",
            style="Muted.TLabel",
        ).pack(side=tk.LEFT)
        self.clear_terms_btn = ttk.Button(
            terms_toolbar, text="Clear", command=self._clear_terms
        )
        self.clear_terms_btn.pack(side=tk.RIGHT, padx=(6, 0))
        self.load_txt_btn = ttk.Button(
            terms_toolbar, text="Load from .txt…", command=self._load_terms_from_file
        )
        self.load_txt_btn.pack(side=tk.RIGHT)

        text_container = ttk.Frame(terms_frame)
        text_container.pack(fill=tk.BOTH, expand=True)
        self.terms_text = tk.Text(
            text_container,
            height=6,
            wrap=tk.WORD,
            font=(self._font_family, 11),
            relief=tk.SOLID,
            borderwidth=1,
            padx=6,
            pady=6,
        )
        terms_scroll = ttk.Scrollbar(
            text_container, orient=tk.VERTICAL, command=self.terms_text.yview
        )
        self.terms_text.configure(yscrollcommand=terms_scroll.set)
        self.terms_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        terms_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        # Step 3: Options & output file
        options_frame = ttk.LabelFrame(
            container,
            text="3. Options and Excel output file",
            padding=10,
            style="Section.TLabelframe",
        )
        options_frame.pack(fill=tk.X, pady=(0, 10))

        checks_grid = ttk.Frame(options_frame)
        checks_grid.pack(fill=tk.X)

        self.whole_word_chk = ttk.Checkbutton(
            checks_grid,
            text="Whole words only",
            variable=self.whole_word_var,
        )
        self.whole_word_chk.grid(row=0, column=0, sticky=tk.W, padx=(0, 24), pady=2)

        self.strict_chk = ttk.Checkbutton(
            checks_grid,
            text="Match case and accents strictly",
            variable=self.strict_case_accents_var,
        )
        self.strict_chk.grid(row=0, column=1, sticky=tk.W, pady=2)

        self.auto_open_chk = ttk.Checkbutton(
            checks_grid,
            text="Open Excel automatically when finished",
            variable=self.auto_open_var,
        )
        self.auto_open_chk.grid(row=1, column=0, sticky=tk.W, padx=(0, 24), pady=2)

        self.ocr_chk = ttk.Checkbutton(
            checks_grid,
            text="Run offline OCR on scanned PDF pages",
            variable=self.enable_ocr_var,
        )
        self.ocr_chk.grid(row=1, column=1, sticky=tk.W, pady=2)
        if not self._ocr_info.available:
            self.ocr_chk.state(["disabled"])

        ttk.Label(
            options_frame,
            text=f"OCR status: {self._ocr_info.message}",
            style="Muted.TLabel",
        ).pack(anchor=tk.W, pady=(4, 8))

        out_row = ttk.Frame(options_frame)
        out_row.pack(fill=tk.X)
        ttk.Label(out_row, text="Save Excel to:").pack(side=tk.LEFT, padx=(0, 8))
        self.output_entry = ttk.Entry(out_row, textvariable=self.output_var)
        self.output_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        self.choose_output_btn = ttk.Button(
            out_row, text="Browse…", command=self._choose_output_file
        )
        self.choose_output_btn.pack(side=tk.RIGHT)

        # Actions & progress
        action_frame = ttk.Frame(container)
        action_frame.pack(fill=tk.X, pady=(2, 8))

        self.search_btn = ttk.Button(
            action_frame,
            text="Search and Export Excel",
            style="Primary.TButton",
            command=self._start_search,
        )
        self.search_btn.pack(side=tk.LEFT)

        self.cancel_btn = ttk.Button(
            action_frame,
            text="Cancel",
            command=self._cancel_search,
            state=tk.DISABLED,
        )
        self.cancel_btn.pack(side=tk.LEFT, padx=(8, 0))

        self.open_excel_btn = ttk.Button(
            action_frame,
            text="Open Last Excel",
            command=self._open_last_excel,
            state=tk.DISABLED,
        )
        self.open_excel_btn.pack(side=tk.RIGHT)

        self.progress_bar = ttk.Progressbar(
            container,
            orient=tk.HORIZONTAL,
            mode="determinate",
            maximum=100,
            variable=self.progress_var,
        )
        self.progress_bar.pack(fill=tk.X, pady=(0, 4))

        ttk.Label(
            container, textvariable=self.status_var, style="Status.TLabel"
        ).pack(anchor=tk.W, pady=(0, 8))

        # Summary panel
        summary_frame = ttk.LabelFrame(
            container,
            text="Last search summary",
            padding=8,
            style="Section.TLabelframe",
        )
        summary_frame.pack(fill=tk.X)

        self.summary_text = tk.Text(
            summary_frame,
            height=4,
            wrap=tk.WORD,
            font=(self._font_family, 10),
            state=tk.DISABLED,
            relief=tk.FLAT,
            background="#F4F6F9",
            padx=6,
            pady=4,
        )
        self.summary_text.pack(fill=tk.X)
        self._set_summary_message(
            "Match counts, scanned PDF pages, and any unreadable files will appear here."
        )

    def _choose_folder(self) -> None:
        selected = filedialog.askdirectory(title="Select document folder")
        if selected:
            self.folder_var.set(selected)
            if not self.output_var.get().strip():
                self.output_var.set(str(default_output_path(Path(selected))))

    def _choose_output_file(self) -> None:
        initial_dir = self.folder_var.get().strip() or str(Path.home())
        selected = filedialog.asksaveasfilename(
            title="Save Excel report as",
            initialdir=initial_dir,
            initialfile="term_finder_results.xlsx",
            defaultextension=".xlsx",
            filetypes=[("Excel Workbook", "*.xlsx")],
        )
        if selected:
            self.output_var.set(selected)

    def _load_terms_from_file(self) -> None:
        selected = filedialog.askopenfilename(
            title="Select terms file (.txt)",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
        )
        if not selected:
            return
        try:
            terms = load_terms_file(selected)
        except OSError as exc:
            messagebox.showerror(
                "Error reading file",
                f"Could not read the terms file:\n{exc}",
            )
            return
        if not terms:
            messagebox.showwarning(
                "Empty file",
                "The selected file does not contain any valid terms.",
            )
            return
        self.terms_text.delete("1.0", tk.END)
        self.terms_text.insert("1.0", "\n".join(terms))
        self.status_var.set(f"Loaded {len(terms)} term(s) from {Path(selected).name}.")

    def _clear_terms(self) -> None:
        self.terms_text.delete("1.0", tk.END)

    def _set_summary_message(self, message: str) -> None:
        self.summary_text.configure(state=tk.NORMAL)
        self.summary_text.delete("1.0", tk.END)
        self.summary_text.insert("1.0", message)
        self.summary_text.configure(state=tk.DISABLED)

    def _set_running_state(self, running: bool) -> None:
        state = tk.DISABLED if running else tk.NORMAL
        self.search_btn.configure(state=state)
        self.choose_folder_btn.configure(state=state)
        self.load_txt_btn.configure(state=state)
        self.clear_terms_btn.configure(state=state)
        self.choose_output_btn.configure(state=state)
        for chk in self.format_checkbuttons:
            chk.configure(state=state)
        self.cancel_btn.configure(state=tk.NORMAL if running else tk.DISABLED)

    def _selected_formats(self) -> tuple[str, ...]:
        return tuple(fmt for fmt, var in self.format_vars.items() if var.get())

    def _start_search(self) -> None:
        folder_str = self.folder_var.get().strip()
        if not folder_str:
            messagebox.showwarning(
                "Folder required",
                "Please choose the folder containing your documents first.",
            )
            return
        folder = Path(folder_str).expanduser()
        if not folder.exists() or not folder.is_dir():
            messagebox.showerror(
                "Invalid folder",
                f"The selected folder does not exist:\n{folder}",
            )
            return

        selected_formats = self._selected_formats()
        if not selected_formats:
            messagebox.showwarning(
                "No formats selected",
                "Please select at least one file format to include.",
            )
            return

        terms = parse_terms_text(self.terms_text.get("1.0", tk.END))
        if not terms:
            messagebox.showwarning(
                "Terms required",
                "Enter at least one term (one per line) or load a .txt file.",
            )
            return

        output_str = self.output_var.get().strip()
        output_path = (
            Path(output_str).expanduser() if output_str else default_output_path(folder)
        )
        if output_path.suffix.lower() != ".xlsx":
            output_path = output_path.with_suffix(".xlsx")
        self.output_var.set(str(output_path))

        strict = self.strict_case_accents_var.get()
        options = SearchOptions(
            whole_word=self.whole_word_var.get(),
            case_sensitive=strict,
            accent_sensitive=strict,
            enable_ocr=self.enable_ocr_var.get() and self._ocr_info.available,
            enabled_formats=selected_formats,
        )

        self._cancel_event = threading.Event()
        self.progress_var.set(0.0)
        self.status_var.set("Starting search…")
        self._set_running_state(True)

        self._worker_thread = threading.Thread(
            target=self._run_search_worker,
            args=(folder, terms, options, output_path),
            daemon=True,
        )
        self._worker_thread.start()

    def _cancel_search(self) -> None:
        if self._cancel_event is not None:
            self._cancel_event.set()
            self.status_var.set("Cancelling search…")
            self.cancel_btn.configure(state=tk.DISABLED)

    def _run_search_worker(
        self,
        folder: Path,
        terms: list[str],
        options: SearchOptions,
        output_path: Path,
    ) -> None:
        def _progress(done: int, total: int, current_file: str) -> None:
            pct = (done / total * 100.0) if total > 0 else 100.0
            msg = (
                f"Scanning {done} of {total}: {current_file}"
                if total > 0
                else "No matching document files found."
            )
            self.root.after(0, self._update_progress, pct, msg)

        try:
            report = search_folder(
                folder,
                terms,
                options,
                progress_callback=_progress,
                cancel_event=self._cancel_event,
            )
            if report.cancelled:
                self.root.after(0, self._on_search_cancelled)
                return
            saved_path = write_excel_report(report, output_path)
            self.root.after(0, self._on_search_complete, report, saved_path)
        except Exception as exc:  # noqa: BLE001
            self.root.after(0, self._on_search_error, str(exc))

    def _update_progress(self, pct: float, message: str) -> None:
        self.progress_var.set(pct)
        self.status_var.set(message)

    def _on_search_cancelled(self) -> None:
        self._set_running_state(False)
        self.status_var.set("Search cancelled by user.")

    def _on_search_error(self, error_msg: str) -> None:
        self._set_running_state(False)
        self.status_var.set("An error occurred during the search.")
        messagebox.showerror(
            "Search error",
            f"Could not complete the search:\n{error_msg}",
        )

    def _on_search_complete(self, report: SearchReport, saved_path: Path) -> None:
        self._set_running_state(False)
        self.progress_var.set(100.0)
        self._last_excel_path = saved_path
        self.open_excel_btn.configure(state=tk.NORMAL)

        zero_terms = report.zero_hit_terms()
        zero_str = ", ".join(zero_terms) if zero_terms else "none"
        summary = (
            f"Files scanned: {len(report.files_discovered)}  |  "
            f"Matches found: {len(report.hits)}  |  "
            f"Scanned PDF pages: {len(report.scanned_pages)}  |  "
            f"Errors: {len(report.errors)}\n"
            f"Terms with zero matches: {zero_str}\n"
            f"Excel saved to: {saved_path}"
        )
        self._set_summary_message(summary)
        self.status_var.set(
            f"Done: {len(report.hits)} match(es) across {len(report.files_discovered)} file(s)."
        )

        if self.auto_open_var.get():
            open_file_in_os(saved_path)

    def _open_last_excel(self) -> None:
        if self._last_excel_path and self._last_excel_path.exists():
            open_file_in_os(self._last_excel_path)


def launch_gui() -> int:
    """Launch the Tkinter graphical interface."""
    root = tk.Tk()
    TermFinderApp(root)
    root.mainloop()
    return 0
