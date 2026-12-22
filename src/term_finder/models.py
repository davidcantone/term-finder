"""Data models for multi-format search and reporting."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable


@dataclass(frozen=True)
class SearchOptions:
    """Configurable options for a search run."""

    whole_word: bool = False
    case_sensitive: bool = False
    accent_sensitive: bool = False
    enable_ocr: bool = False
    ocr_languages: str = "eng+spa"
    workers: int | None = None
    snippet_radius: int = 160
    enabled_formats: tuple[str, ...] | None = None


@dataclass(frozen=True)
class SearchHit:
    """A single term match inside a document."""

    term: str
    file_rel_path: str
    location: str
    sort_order: int
    context: str
    format_label: str = "PDF"
    via_ocr: bool = False


@dataclass(frozen=True)
class ScannedPage:
    """A PDF page with no extractable text layer."""

    file_rel_path: str
    page: int
    status: str = "page without text (scanned)"


@dataclass(frozen=True)
class FileError:
    """A file that could not be opened or parsed."""

    file_rel_path: str
    error_type: str
    detail: str


@dataclass
class FileSearchResult:
    """Complete result from scanning a single file."""

    file_rel_path: str
    format_label: str = "PDF"
    units_processed: int = 0
    hits: list[SearchHit] = field(default_factory=list)
    scanned_pages: list[ScannedPage] = field(default_factory=list)
    error: FileError | None = None


@dataclass
class SearchReport:
    """Aggregated search report across an entire folder tree."""

    root_folder: Path
    terms: list[str]
    options: SearchOptions
    files_discovered: list[str] = field(default_factory=list)
    hits: list[SearchHit] = field(default_factory=list)
    scanned_pages: list[ScannedPage] = field(default_factory=list)
    errors: list[FileError] = field(default_factory=list)
    total_units_processed: int = 0
    started_at: datetime = field(default_factory=datetime.now)
    finished_at: datetime | None = None
    cancelled: bool = False

    def counts_by_file_and_term(self) -> dict[str, dict[str, int]]:
        """Return a mapping of file -> term -> match count."""
        matrix: dict[str, dict[str, int]] = {
            rel: {term: 0 for term in self.terms} for rel in self.files_discovered
        }
        for hit in self.hits:
            if hit.file_rel_path not in matrix:
                matrix[hit.file_rel_path] = {term: 0 for term in self.terms}
            matrix[hit.file_rel_path][hit.term] = (
                matrix[hit.file_rel_path].get(hit.term, 0) + 1
            )
        return matrix

    def total_hits_per_term(self) -> dict[str, int]:
        """Return total match counts per searched term."""
        totals = {term: 0 for term in self.terms}
        for hit in self.hits:
            totals[hit.term] = totals.get(hit.term, 0) + 1
        return totals

    def zero_hit_terms(self) -> list[str]:
        """Return searched terms that produced zero matches."""
        totals = self.total_hits_per_term()
        return [term for term in self.terms if totals.get(term, 0) == 0]


ProgressCallback = Callable[[int, int, str], None]
