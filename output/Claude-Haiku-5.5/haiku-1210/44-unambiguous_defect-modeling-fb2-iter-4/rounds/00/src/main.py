"""Program entry point: python src/main.py [options]

The directory containing this file is added to sys.path so that the
top-level modules (data_loader, models, pathfinding, ...) can be imported
no matter where the program is launched from.
"""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from cli import main  # noqa: E402


if __name__ == "__main__":
    sys.exit(main())
