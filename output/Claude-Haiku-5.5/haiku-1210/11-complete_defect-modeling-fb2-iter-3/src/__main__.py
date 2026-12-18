"""Entry point: ``python -m src`` (run from the project root)."""

import os
import sys

# Make sibling modules (cli, utils, scoring) importable as top-level modules.
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
