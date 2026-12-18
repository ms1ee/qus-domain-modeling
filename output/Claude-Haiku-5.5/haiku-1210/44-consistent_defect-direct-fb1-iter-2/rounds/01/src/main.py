"""Entry point: run with ``python src/main.py [options]``."""

import sys

try:
    from .cli import main
except ImportError:  # executed as a script (src/ is the script directory)
    from cli import main

if __name__ == "__main__":
    sys.exit(main())
