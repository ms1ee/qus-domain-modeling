"""Program entry point.

Run from the project root with:
    python -m src.main [--format json] [--mode least_transfer] ...
"""
from __future__ import annotations

import os
import sys

try:
    from .cli import main
except ImportError:  # executed as a plain script: make the package importable
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from src.cli import main  # type: ignore[no-redef]


if __name__ == "__main__":
    sys.exit(main())
