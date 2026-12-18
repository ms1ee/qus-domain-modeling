"""Program entry point.

Usage (from the project root):
    python src/main.py [--format json] [--mode comprehensive] ...
    python -m src.main [...]
"""

import os
import sys

# Make the sibling modules importable regardless of the working directory.
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from cli import main  # noqa: E402


if __name__ == "__main__":
    sys.exit(main())
