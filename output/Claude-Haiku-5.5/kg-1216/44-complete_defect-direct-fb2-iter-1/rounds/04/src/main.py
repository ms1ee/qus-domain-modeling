"""Entry point: python src/main.py [options]"""

import os
import sys

# Make sibling modules importable regardless of the current working directory.
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
