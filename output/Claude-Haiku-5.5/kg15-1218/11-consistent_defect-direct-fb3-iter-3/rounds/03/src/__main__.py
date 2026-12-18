"""Allows running the platform with: python -m src [command] [options]."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
