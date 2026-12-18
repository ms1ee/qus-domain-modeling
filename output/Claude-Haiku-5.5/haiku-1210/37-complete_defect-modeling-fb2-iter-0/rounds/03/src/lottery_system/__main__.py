"""Entry point: run with `python -m lottery_system` from the src directory."""

import sys

from .cli import main


if __name__ == "__main__":
    sys.exit(main())
