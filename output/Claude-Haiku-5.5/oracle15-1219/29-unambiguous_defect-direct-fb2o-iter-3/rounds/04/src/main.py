"""Command-line entry point for the food delivery dispatch simulator.

Run with ``python src/main.py``. The directory containing this file is added
to ``sys.path`` so that all modules under ``src/`` can import one another.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import main  # noqa: E402  (import after sys.path adjustment)

if __name__ == "__main__":
    sys.exit(main())
