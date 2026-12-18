"""Allow the program to be started with ``python -m src``."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
