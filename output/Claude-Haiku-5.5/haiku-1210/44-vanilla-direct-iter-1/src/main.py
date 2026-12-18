"""Entry point for the Beijing Subway fare calculation system.

Usage (from any directory):
    python src/main.py [--mode MODE] [--format text|json] [--output_file PATH]
                       [--max_transfers N] [--line_preference "Line 1"]
                       [--check_data]
"""

import sys

from cli import main

if __name__ == "__main__":
    sys.exit(main())
