"""Program entry point.

Run from the project root with:
    python -m src
or:
    python src/main.py
"""

import os
import sys

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from src.menu import run_app  # noqa: E402


def main() -> None:
    run_app()


if __name__ == "__main__":
    main()
