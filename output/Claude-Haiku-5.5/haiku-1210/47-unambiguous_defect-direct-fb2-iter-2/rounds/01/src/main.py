"""Entry point for the library management system.

Run from the project root with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.app import run_app  # noqa: E402


def main():
    try:
        run_app()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting the system. Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
