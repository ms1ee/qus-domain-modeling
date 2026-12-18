"""Entry point of the command-line data preprocessing and analysis tool.

Run with either:
    python -m src.main
    python src/main.py
"""
import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.cli import run  # noqa: E402


def main() -> None:
    run()


if __name__ == "__main__":
    main()
