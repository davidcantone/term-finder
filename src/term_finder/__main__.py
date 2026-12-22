"""Main entry point for Term Finder (GUI or CLI)."""

from __future__ import annotations

import multiprocessing
import sys
from typing import Sequence


def main(argv: Sequence[str] | None = None) -> int:
    """Launch the GUI when called with no arguments (or --gui), otherwise run the CLI."""
    multiprocessing.freeze_support()
    args = list(sys.argv[1:] if argv is None else argv)

    if not args or args == ["--gui"]:
        from .gui import launch_gui

        return launch_gui()

    from .cli import run_cli

    return run_cli(args)


if __name__ == "__main__":
    raise SystemExit(main())
