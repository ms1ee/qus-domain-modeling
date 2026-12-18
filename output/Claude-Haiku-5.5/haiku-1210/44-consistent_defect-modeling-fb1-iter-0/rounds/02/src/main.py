"""
Program entry point.

Usage (from the project root or any directory):
    python src/main.py [--mode ...] [--format ...] [--output_file ...]
"""

import os
import sys

# Make the modules in src/ importable as top-level modules.
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
