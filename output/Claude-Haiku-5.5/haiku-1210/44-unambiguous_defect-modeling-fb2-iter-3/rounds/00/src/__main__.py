"""Allow ``python -m src`` as an alternative entry point."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from cli import main as run_cli  # noqa: E402


if __name__ == "__main__":
    sys.exit(run_cli())
