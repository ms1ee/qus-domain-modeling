"""Program entry point: python -m src.main  (or python src/main.py from the project root)."""

import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.cli import CLI  # noqa: E402


def main() -> None:
    CLI().run()


if __name__ == "__main__":
    main()
