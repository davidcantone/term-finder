# Term Finder (macOS & Windows · 100% Offline)

A fast, simple desktop tool to search a folder of documents (including subfolders) for a list of terms or phrases and export a clean **Excel (`.xlsx`)** report.

Repository: [https://github.com/davidcantone/term-finder](https://github.com/davidcantone/term-finder)  
Downloads: [GitHub Releases](https://github.com/davidcantone/term-finder/releases)

Compatible with **macOS** (Apple Silicon M1–M4 and Intel) and **Windows 10 / 11**.

![Term Finder Desktop GUI](docs/screenshots/term_finder_gui.png)

---

## Privacy & Offline Guarantee

- **Everything runs locally on your computer**: no document, search term, or Excel report ever leaves your machine.
- **No internet, no cloud services, and no telemetry**: designed for confidential legal, business, and research documents.
- Prebuilt apps from [GitHub Releases](https://github.com/davidcantone/term-finder/releases) run **100% offline from the very first launch**.
- The source launchers (`Start (Mac).command` and `Start (Windows).bat`) only need internet on the **first run** to install pinned local libraries (`PyMuPDF`, `openpyxl`, `python-docx`); every run after that works completely offline.

---

## Supported File Formats

| Format | Extensions | Location Reported | Highlights |
| --- | --- | --- | --- |
| **PDF** | `.pdf` | `p. N` | Fast extraction via PyMuPDF; detects scanned pages (`page without text (scanned)`); skips & reports encrypted/corrupt PDFs; optional offline Tesseract OCR |
| **Word** | `.docx` | `para. N`, `table T (row R, col C)`, `header/footer`, `footnote N` | Searches body paragraphs, tables, headers, footers, footnotes, and endnotes |
| **Excel** | `.xlsx` | `sheet 'Name', cell B12` | Searches all sheets (including hidden) using cached formula values (`data_only=True`); skips Term Finder's own reports; reports corrupt/password-protected workbooks |
| **WebVTT Subtitles** | `.vtt` (incl. `*.cc.vtt`, `*.en.vtt`) | `HH:MM:SS` | Strips `<c>` / `<v Speaker>` tags and matches phrases spanning consecutive cues |
| **Markdown** | `.md`, `.markdown` | `line N` | Matches multi-line and hyphenated phrases while reporting exact starting line numbers |
| **HTML** | `.htm`, `.html` | `line N` | Extracts visible text only (skips `<script>`/`<style>`), decodes entities, handles charset `<meta>` / UTF-8 / CP1252 |

---

## Installation on macOS (Apple Silicon & Intel)

### Option A — Download the Prebuilt App (Recommended)

1. Open [GitHub Releases](https://github.com/davidcantone/term-finder/releases) and download the macOS `.zip`:
   - **All Macs (Intel & Apple Silicon M1–M4 via Rosetta 2)**: `Term-Finder-macOS-x86_64.zip`
   - **Apple Silicon native (when available on the Release)**: `Term-Finder-macOS-arm64.zip`
2. Double-click the `.zip` to extract **`Term Finder.app`** and drag it into **Applications**.
3. **First launch (macOS Gatekeeper notice)**:
   - Because this app is not notarized via the Mac App Store, macOS may say it cannot verify the developer.
   - Right-click (or `Control + click`) **`Term Finder.app`** -> **Open** -> click **Open**.
   - On macOS Sequoia (15+) or newer, if only *Done* is shown: open **System Settings -> Privacy & Security**, scroll down to the *Term Finder* message, and click **Open Anyway**. You only need to do this once.

### Option B — Run from Source (`Start (Mac).command`)

1. Install **Python 3** (one-time) from [https://www.python.org/downloads/macos/](https://www.python.org/downloads/macos/).
2. Double-click **`Start (Mac).command`** (on first launch, right-click -> **Open** to pass Gatekeeper).
3. On first launch it creates a local `.venv` and installs pinned dependencies; afterward it launches immediately and works offline.

---

## Installation on Windows 10 & Windows 11

### Option A — Download the Prebuilt Executable (Recommended)

1. Open [GitHub Releases](https://github.com/davidcantone/term-finder/releases) and download **`Term-Finder-Windows-x64.zip`**.
2. Right-click the `.zip` -> **Extract All…** to get **`Term Finder.exe`**.
3. **First launch (Windows SmartScreen notice)**:
   - Windows Defender SmartScreen may show a blue dialog saying *"Windows protected your PC"*.
   - Click **More info** -> **Run anyway**. You only need to do this once.

### Option B — Run from Source (`Start (Windows).bat`)

1. Install **Python 3** (one-time) from [https://www.python.org/downloads/windows/](https://www.python.org/downloads/windows/).
   - **IMPORTANT**: On the first installer screen, check **"Add python.exe to PATH"** before clicking *Install Now*.
2. Double-click **`Start (Windows).bat`** (if SmartScreen appears, click **More info -> Run anyway**).
3. On first launch it creates `.venv` and installs pinned dependencies; afterward it opens the app directly offline.

---

## How to Use (Desktop GUI)

1. **Choose folder & formats**: click **Choose folder…** to pick the folder containing your documents (subfolders are scanned automatically). Check or uncheck any of the 6 formats (all are checked by default).
2. **Enter terms**: type words or phrases, **one per line**, or click **Load from .txt…** to import a list.
3. **Matching & options**:
   - **Case-insensitive and accent-insensitive by default** (e.g., `articulo` matches `artículo`, `resume` matches `résumé`, `lease` matches `LEASE`).
   - Matches **multi-word phrases wrapped across line breaks** (or consecutive VTT subtitle cues) and **hyphenated line-end words** (`agree-` + newline + `ment`).
   - Enable **Whole words only** to avoid partial-word matches.
   - Enable **Open Excel automatically when finished** to open the report immediately.
4. Click **Search and Export Excel**. Watch live progress or cancel at any time.

---

## Excel Report Structure

The generated `.xlsx` workbook contains **3 sheets**:

1. **`Matches`**: one row per hit with `Term`, `File` (relative path), `Format`, `Location` (`p. 3`, `sheet 'Clauses', cell C2`, `00:12:34`, `para. 12`, `line 40`), `Order` (numeric sort key), and `Context` (~1 sentence around the match).
2. **`Summary`**: scan metadata, a **Matches by term and file** count matrix with totals, and a highlighted **Terms with zero matches** section.
3. **`Scanned & errors`**: lists encrypted/corrupt files that were safely skipped, and any scanned PDF pages reported as `page without text (scanned)`.

---

## Optional Offline OCR (for Scanned PDFs)

Term Finder automatically detects scanned PDF pages with no text layer and lists them in `Scanned & errors`. To extract text from those pages **100% offline**, install **Tesseract**:

- **macOS** (via [Homebrew](https://brew.sh)):
  ```bash
  brew install tesseract tesseract-lang
  ```
- **Windows 10/11**:
  1. Install Tesseract from [UB Mannheim Tesseract](https://github.com/UB-Mannheim/tesseract/wiki).
  2. During setup, select any extra language packs you need (e.g. Spanish `spa`) under *Additional language data*.
  3. Install to the default folder (`C:\Program Files\Tesseract-OCR`).

Restart Term Finder and check **Run offline OCR on scanned PDF pages**. OCR runs strictly in memory on scanned pages only, without modifying original PDFs.

---

## Command-Line Interface (CLI)

**macOS / Linux:**
```bash
PYTHONPATH=src .venv/bin/python -m term_finder \
  --folder ./samples \
  --terms-file ./samples/sample_terms.txt \
  --output ./results.xlsx
```

**Windows (PowerShell):**
```powershell
$env:PYTHONPATH="src"
.\.venv\Scripts\python.exe -m term_finder `
  --folder .\samples `
  --terms-file .\samples\sample_terms.txt `
  --output .\results.xlsx
```

Filter specific formats with `--formats pdf docx xlsx vtt md html` or view all flags with `--help`.

---

## Building Standalone Executables & Automated Releases

- **macOS**: `./scripts/build_macos_app.sh` -> builds `dist/Term Finder.app` and `dist/Term-Finder-macOS-<arch>.zip`.
- **Windows (PowerShell)**: `.\scripts\build_windows_exe.ps1` -> builds `dist\Term Finder.exe` and `dist\Term-Finder-Windows-x64.zip`.
- **GitHub Actions CI**: `.github/workflows/build.yml` runs `pytest` on Ubuntu, macOS, and Windows, builds macOS (`arm64`, `x86_64`) and Windows (`x64`) zips, and attaches them to a GitHub Release whenever a `v*` tag is pushed.

---

## Adding More Formats

Each format is a small plugin subclassing `FormatReader` in `src/term_finder/readers/`. To add a new format, create a reader module implementing `search_file(...)` and register it in `src/term_finder/readers/__init__.py`.

---

## Running Tests

```bash
.venv/bin/pytest -v
```

## License

MIT — see [LICENSE](LICENSE).
