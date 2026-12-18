"""Program entry point.

Run from the project root with either:
    python src/main.py
    python -m src.main
"""
import os
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from src.cli import run  # noqa: E402


if __name__ == "__main__":
    run()
