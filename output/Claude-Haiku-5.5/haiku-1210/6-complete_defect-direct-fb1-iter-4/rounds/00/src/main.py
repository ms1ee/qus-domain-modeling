"""Entry point of the command-line data preprocessing and analysis tool.

Run from the project root with either:
    python -m src.main
    python src/main.py
"""
import os
import sys

if __package__ in (None, ""):
    # Allow running as a plain script: make the project root importable.
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.cli import run  # noqa: E402


if __name__ == "__main__":
    run()
