"""Program entry point.

Run either with ``python -m src.main`` from the project root or with
``python src/main.py``.
"""
import os
import sys

if __package__ in (None, ""):
    # Allow ``python src/main.py`` by making the project root importable.
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.cli import run  # noqa: E402


def main():
    run()


if __name__ == "__main__":
    main()
