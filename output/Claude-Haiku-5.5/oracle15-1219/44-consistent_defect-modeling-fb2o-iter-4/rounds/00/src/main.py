"""Entry point of the Beijing Subway fare calculation system.

Usage (from any directory):
    python src/main.py [--mode shortest_distance|least_transfer|comprehensive]
                       [--max_transfers N] [--line_preference "Line 1"]
                       [--format text|json] [--output_file PATH] [--check_data]
"""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from cli import run  # noqa: E402


def main() -> int:
    """Run the command-line program and return its exit code."""
    return run()


if __name__ == "__main__":
    sys.exit(main())
