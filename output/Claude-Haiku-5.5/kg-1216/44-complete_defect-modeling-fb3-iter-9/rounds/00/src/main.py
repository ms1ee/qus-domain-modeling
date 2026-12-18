"""Program entry point: run with ``python src/main.py``."""

import os
import sys

# Make sibling modules importable regardless of the current working directory.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cli import main  # noqa: E402


if __name__ == "__main__":
    sys.exit(main())
