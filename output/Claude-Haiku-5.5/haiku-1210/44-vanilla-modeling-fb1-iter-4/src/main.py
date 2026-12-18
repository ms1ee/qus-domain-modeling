"""Entry point for the Beijing Subway fare calculation CLI.

Can be run either as ``python src/main.py`` or ``python -m src.main``.
"""
import os
import sys

# Make the modules in this directory importable with plain (bare) module names,
# regardless of the current working directory or how the program is launched.
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from cli import main  # noqa: E402


if __name__ == "__main__":
    sys.exit(main())
