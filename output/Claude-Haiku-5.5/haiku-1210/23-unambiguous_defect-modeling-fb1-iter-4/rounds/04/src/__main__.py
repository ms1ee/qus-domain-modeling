"""Allow running the interpreter with `python -m src`."""

import sys

from src.repl import main

if __name__ == "__main__":
    sys.exit(main())
