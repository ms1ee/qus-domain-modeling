"""Program entry point: ``python src/main.py [options]``.

Adds this directory to ``sys.path`` so that the flat module layout under
``src/`` can be imported no matter where the program is started from.
"""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from cli import main  # noqa: E402  (import after sys.path adjustment)

if __name__ == "__main__":
    sys.exit(main())
