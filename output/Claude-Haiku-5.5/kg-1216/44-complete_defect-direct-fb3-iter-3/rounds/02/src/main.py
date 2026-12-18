"""Entry point of the Beijing Subway fare calculation system.

Run with:
    python src/main.py [--output_file PATH] [--format text|json]
                       [--mode shortest_distance|least_transfer|comprehensive]
                       [--max_transfers N] [--line_preference LINE]
                       [--check_data]
"""

import os
import sys

# Make the sibling modules importable regardless of the working directory
# and of whether the program is started as a script or as a module.
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from cli import run_cli  # noqa: E402  (import after sys.path adjustment)


def main(argv=None) -> int:
    """Run the command-line program and return the process exit code."""
    return run_cli(argv)


if __name__ == "__main__":
    sys.exit(main())
