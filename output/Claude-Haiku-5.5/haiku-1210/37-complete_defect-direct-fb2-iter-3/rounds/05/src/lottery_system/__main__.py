"""Entry point for running the lottery system with ``python -m lottery_system``."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
