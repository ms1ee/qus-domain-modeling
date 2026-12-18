"""Entry point for `python -m lottery_system` (run from the src/ directory)."""

import sys

from lottery_system.cli import main

if __name__ == "__main__":
    sys.exit(main())
