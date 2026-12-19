"""Entry point for the Beijing Subway fare calculation system.

Run with either:
    python src/main.py [options]
    python -m src.main [options]
"""
import os
import sys

# Make the modules in this directory importable as top-level modules,
# regardless of the current working directory.
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from cli import main  # noqa: E402  (import after sys.path adjustment)


if __name__ == "__main__":
    sys.exit(main())
