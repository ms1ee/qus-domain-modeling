"""Entry point for the Beijing Subway fare calculation CLI.

Usage examples:
    python src/main.py
    python src/main.py --mode least_transfer --format json
    python src/main.py --check_data
"""

import os
import sys

# Make sibling modules importable regardless of the current working directory.
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from cli import main  # noqa: E402


if __name__ == "__main__":
    sys.exit(main())
