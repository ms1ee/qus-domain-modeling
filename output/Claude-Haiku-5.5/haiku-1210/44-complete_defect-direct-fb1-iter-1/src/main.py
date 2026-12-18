"""Entry point for the Beijing Subway fare calculation CLI.

Can be run as ``python src/main.py`` or ``python -m src.main`` from any
working directory. The directory containing this file is placed on
``sys.path`` so that all sibling modules can be imported by their bare names.
"""
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from cli import main  # noqa: E402  (import after sys.path adjustment)


if __name__ == "__main__":
    sys.exit(main())
