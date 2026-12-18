"""Program entry point.

Usage (from the project root):
    python -m src.main [--output_file PATH] [--format text|json]
                       [--mode shortest_distance|least_transfer|comprehensive]
                       [--max_transfers N] [--line_preference "Line 1"]
                       [--check_data]
"""

import sys

from .cli import main as cli_main


def main(argv=None):
    """Run the command-line application and return the process exit code."""
    return cli_main(argv)


if __name__ == "__main__":
    sys.exit(main())
