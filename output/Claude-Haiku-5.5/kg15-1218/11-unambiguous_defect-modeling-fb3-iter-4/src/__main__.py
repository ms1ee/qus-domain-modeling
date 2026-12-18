"""Allows the platform to be started with `python -m src` from the project root."""

import sys
from pathlib import Path

_SRC_DIR = str(Path(__file__).resolve().parent)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
