"""Offline OCR detection and execution using local Tesseract (macOS, Windows, Linux)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class OcrAvailability:
    """Status of local offline OCR availability."""

    available: bool
    tesseract_path: str | None
    installed_languages: tuple[str, ...]
    resolved_languages: str | None
    message: str


def candidate_tesseract_paths(platform: str | None = None) -> list[str]:
    """Return common local Tesseract executable paths for the given OS."""
    plat = platform or sys.platform
    if plat == "darwin":
        return [
            "/opt/homebrew/bin/tesseract",
            "/usr/local/bin/tesseract",
        ]
    if plat.startswith("win"):
        candidates = [
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        ]
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            candidates.append(
                str(Path(local_app_data) / "Programs" / "Tesseract-OCR" / "tesseract.exe")
            )
        return candidates
    return ["/usr/bin/tesseract", "/usr/local/bin/tesseract"]


def find_tesseract_executable(platform: str | None = None) -> str | None:
    """Locate a local Tesseract binary in PATH or standard installation paths."""
    found = shutil.which("tesseract")
    if found:
        return found
    for candidate in candidate_tesseract_paths(platform):
        if shutil.which(candidate) or Path(candidate).is_file():
            return candidate
    return None


def check_ocr_availability(preferred_languages: str = "eng+spa") -> OcrAvailability:
    """Check whether local Tesseract is installed and which languages are available."""
    tesseract_path = find_tesseract_executable()
    if not tesseract_path:
        return OcrAvailability(
            available=False,
            tesseract_path=None,
            installed_languages=(),
            resolved_languages=None,
            message="Tesseract not installed. Scanned PDF pages will be listed in the Excel report.",
        )

    installed: tuple[str, ...] = ()
    try:
        proc = subprocess.run(
            [tesseract_path, "--list-langs"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
        langs = [ln for ln in lines if " " not in ln and not ln.endswith(":")]
        installed = tuple(langs)
    except (OSError, subprocess.SubprocessError):
        installed = ()

    requested = [lang.strip() for lang in preferred_languages.split("+") if lang.strip()]
    if installed:
        usable = [lang for lang in requested if lang in installed]
        if not usable:
            usable = [installed[0]]
        resolved = "+".join(usable)
    else:
        resolved = preferred_languages

    return OcrAvailability(
        available=True,
        tesseract_path=tesseract_path,
        installed_languages=installed,
        resolved_languages=resolved,
        message=f"Offline OCR available (Tesseract, languages: {resolved}).",
    )


def ocr_image_bytes(
    png_bytes: bytes,
    *,
    tesseract_path: str,
    languages: str = "eng+spa",
    timeout_seconds: int = 60,
) -> str:
    """Run Tesseract on PNG bytes in memory without writing temporary files to disk."""
    try:
        proc = subprocess.run(
            [tesseract_path, "stdin", "stdout", "-l", languages, "--psm", "3"],
            input=png_bytes,
            capture_output=True,
            timeout=timeout_seconds,
            check=False,
        )
        if proc.returncode != 0:
            return ""
        return proc.stdout.decode("utf-8", errors="replace")
    except (OSError, subprocess.SubprocessError):
        return ""
