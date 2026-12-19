"""Entry point for the Beijing Subway fare calculation system.

Run with:
    python src/main.py [--output_file PATH] [--format {text,json}]
                       [--mode {shortest_distance,least_transfer,comprehensive}]
                       [--max_transfers N] [--line_preference "Line 1"]
                       [--check_data]
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from cli import main  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(main())
