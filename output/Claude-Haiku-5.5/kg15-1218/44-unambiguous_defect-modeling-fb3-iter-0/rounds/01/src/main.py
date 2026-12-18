"""
Program entry point.

Usage (from the project root):
    python src/main.py [--mode MODE] [--max_transfers N] [--line_preference LINE]
                       [--format text|json] [--output_file PATH] [--check_data]
"""

import sys

from cli import main

if __name__ == "__main__":
    sys.exit(main())
