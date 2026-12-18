"""Entry point allowing ``python -m src`` to start the CLI."""

import sys

from src.cli import main


if __name__ == "__main__":
    sys.exit(main())
