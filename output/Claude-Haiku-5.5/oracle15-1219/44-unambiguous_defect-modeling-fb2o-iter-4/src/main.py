"""Entry point for the Beijing Subway fare calculation CLI.

Run with:  python src/main.py [options]
"""

import os
import sys

# Make sibling modules (data_loader, models, ...) importable regardless of
# the current working directory.
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from cli import main as cli_main  # noqa: E402


if __name__ == "__main__":
    sys.exit(cli_main())
