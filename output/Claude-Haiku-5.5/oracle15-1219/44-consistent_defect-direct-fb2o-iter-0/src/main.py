"""Entry point of the Beijing Subway fare calculation system.

Usage (from the project root):
    python src/main.py [--format text|json] [--mode MODE] [--max_transfers N]
                       [--line_preference "Line 1"] [--output_file PATH]
                       [--check_data]
"""

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from cli import main  # noqa: E402  (import after path setup)


if __name__ == "__main__":
    sys.exit(main())
