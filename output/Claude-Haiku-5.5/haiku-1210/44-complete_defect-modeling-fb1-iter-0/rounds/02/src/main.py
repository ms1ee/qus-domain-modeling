"""Entry point of the Beijing Subway fare calculation system.

Usage (from any working directory):
    python src/main.py [--output_file PATH] [--format text|json]
                       [--mode shortest_distance|least_transfer|comprehensive]
                       [--max_transfers N] [--line_preference "Line 1"]
                       [--check_data]
"""

import os
import sys

# Make the project root importable so that the "src" package can be resolved
# regardless of the current working directory or how this file is launched.
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from src.cli import main  # noqa: E402


if __name__ == "__main__":
    sys.exit(main())
