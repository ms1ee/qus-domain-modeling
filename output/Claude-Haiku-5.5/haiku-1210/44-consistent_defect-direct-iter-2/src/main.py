"""Entry point of the Beijing Subway fare calculation system.

Usage (from any directory):
    python src/main.py [--mode MODE] [--format text|json] [--max_transfers N]
                       [--line_preference LINE] [--output_file PATH] [--check_data]
"""

import sys

from cli import main

if __name__ == "__main__":
    sys.exit(main())
