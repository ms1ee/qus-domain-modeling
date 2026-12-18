"""Allow ``python -m src`` to start the command-line interface."""

import sys

from src.cli import main

if __name__ == "__main__":
    sys.exit(main())
