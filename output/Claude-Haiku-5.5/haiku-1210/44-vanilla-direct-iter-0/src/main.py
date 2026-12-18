"""Program entry point: python src/main.py [options]

Works from any working directory because the src/ directory is added to
sys.path before the top-level modules are imported.
"""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from cli import main  # noqa: E402


if __name__ == "__main__":
    sys.exit(main())
