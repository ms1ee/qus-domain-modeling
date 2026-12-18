"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
(Running `python main.py` from inside src/ also works.)
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.app import run  # noqa: E402

if __name__ == "__main__":
    run()
