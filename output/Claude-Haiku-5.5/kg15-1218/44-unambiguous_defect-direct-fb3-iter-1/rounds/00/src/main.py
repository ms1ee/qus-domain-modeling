"""Program entry point for the Beijing Subway fare calculation system.

Run either of the following from the project root:

    python src/main.py --help
    python -m src.main --help
"""

import os
import sys

# Make the modules in this directory importable as top-level modules, no
# matter which working directory the program is started from.
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from cli import main  # noqa: E402  (import after sys.path adjustment)


if __name__ == "__main__":
    sys.exit(main())
