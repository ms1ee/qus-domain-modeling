"""Entry point: ``python src/main.py [options]``.

Works from any working directory because the src/ directory is put on sys.path.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cli import main  # noqa: E402


if __name__ == "__main__":
    sys.exit(main())
