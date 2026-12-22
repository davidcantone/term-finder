"""Plugin interface for document format readers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from ..models import FileSearchResult, SearchOptions
from ..text_utils import CompiledTerm


class FormatReader(ABC):
    """Base interface implemented by every document format reader."""

    format_id: str
    display_name: str
    short_label: str
    extensions: tuple[str, ...]

    def matches_path(self, path: Path) -> bool:
        """Return True if this reader handles the given file path."""
        lower_name = path.name.lower()
        return any(lower_name.endswith(ext) for ext in self.extensions)

    @abstractmethod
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
        """Extract text from `path`, match `compiled_terms`, and return hits/errors."""
