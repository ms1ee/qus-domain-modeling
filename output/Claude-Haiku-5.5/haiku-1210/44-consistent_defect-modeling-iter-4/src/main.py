"""Entry point: ``python src/main.py [options]`` or ``python -m src.main [options]``."""

import sys

try:
    from .cli import main
except ImportError:  # executed when src/ is on sys.path directly
    from cli import main


if __name__ == "__main__":
    sys.exit(main())
