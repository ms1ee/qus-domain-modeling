"""
Program entry point for the Beijing Subway fare calculation system.

Run with:
    python src/main.py [--mode ...] [--format ...] [--output_file ...]
                       [--max_transfers N] [--line_preference "Line 1"]
                       [--check_data]
"""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from cli import main as cli_main  # noqa: E402


def main(argv=None):
    """Run the CLI and return its exit code."""
    return cli_main(argv)


if __name__ == "__main__":
    sys.exit(main())
