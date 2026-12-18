"""Program entry point.

Run from the repository root with:
    python src/main.py [--format text|json] [--mode ...] [--max_transfers N]
                       [--line_preference "Line 1"] [--output_file PATH] [--check_data]
"""

import sys

from cli import run_cli


def main(argv=None):
    """Start the command-line application and return its exit code."""
    return run_cli(argv)


if __name__ == "__main__":
    sys.exit(main())
