"""Entry point for the Beijing Subway fare calculation system.

Run from any working directory, for example:
    python src/main.py --mode comprehensive --format text
"""

import sys

from cli import main


if __name__ == "__main__":
    sys.exit(main())
