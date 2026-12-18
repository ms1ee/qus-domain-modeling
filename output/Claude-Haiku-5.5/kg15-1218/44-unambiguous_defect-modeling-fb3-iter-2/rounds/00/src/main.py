"""Executable entry point of the Beijing Subway fare calculation system.

Run from the project root with:
    python -m src.main [options]
or:
    python src/main.py [options]
"""

import os
import sys

if __package__ in (None, ""):
    # Allow running as a plain script: make the project root importable.
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
