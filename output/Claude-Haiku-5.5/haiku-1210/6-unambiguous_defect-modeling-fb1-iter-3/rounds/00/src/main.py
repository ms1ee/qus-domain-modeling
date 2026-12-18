"""Entry point of the command-line data preprocessing and analysis tool.

Run from the project root with either:
    python -m src.main
    python src/main.py
"""

import os
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from src.cli import main  # noqa: E402


if __name__ == "__main__":
    main()
