"""
Entry point of the Beijing Subway fare calculation system.

Usage:
    python src/main.py [--mode MODE] [--max_transfers N] [--line_preference LINE]
                       [--format text|json] [--output_file PATH] [--check_data]
"""

import os
import sys

# Make sibling modules importable regardless of the current working directory.
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
