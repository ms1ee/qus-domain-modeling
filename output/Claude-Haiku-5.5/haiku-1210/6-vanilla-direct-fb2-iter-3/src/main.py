"""Program entry point.

Run from the project root with:  python -m src.main   (or: python -m src)
"""

from __future__ import annotations

from .cli import run_app


def main() -> int:
    """Start the interactive command-line application."""
    run_app()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
