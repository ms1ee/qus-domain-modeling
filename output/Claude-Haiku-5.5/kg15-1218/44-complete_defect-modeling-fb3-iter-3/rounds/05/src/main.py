"""Program entry point.

Run with either:
    python src/main.py [options]
    python -m src.main [options]
"""

import os
import sys

# Make sibling modules importable regardless of how the program is started.
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
