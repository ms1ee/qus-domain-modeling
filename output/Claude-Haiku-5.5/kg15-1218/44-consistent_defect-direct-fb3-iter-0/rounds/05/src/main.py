"""Program entry point for the Beijing Subway fare calculation system.

Run from any directory with:
    python src/main.py [options]
or
    python -m src.main [options]
"""

import os
import sys

# Make the modules in this directory importable by their plain names.
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)


def run():
    """Import the CLI lazily (after sys.path is prepared) and run it."""
    from cli import main
    return main()


if __name__ == "__main__":
    sys.exit(run())
