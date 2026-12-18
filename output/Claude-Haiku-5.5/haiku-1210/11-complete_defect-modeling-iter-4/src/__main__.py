"""Allows the platform to be executed with ``python -m src``."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
