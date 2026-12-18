"""Entry point of the Beijing Subway fare calculation system.

Usage (from the project root):
    python src/main.py [--mode shortest_distance|least_transfer|comprehensive]
                       [--format text|json] [--output_file PATH]
                       [--max_transfers N] [--line_preference "Line 1"]
                       [--check_data]
"""

import sys

from cli import main

if __name__ == "__main__":
    sys.exit(main())
