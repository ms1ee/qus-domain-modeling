"""Program entry point for the command-line data preprocessing and analysis tool."""
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from ui import run_app  # noqa: E402

if __name__ == "__main__":
    run_app()
