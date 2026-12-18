"""Executable entry point of the Beijing Subway fare calculation system.

Run from the src directory:  python main.py [options]
or from anywhere:            python path/to/src/main.py [options]
"""

import os
import sys

# Make sibling modules importable regardless of the current working directory.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cli import run  # noqa: E402


if __name__ == "__main__":
    sys.exit(run())
