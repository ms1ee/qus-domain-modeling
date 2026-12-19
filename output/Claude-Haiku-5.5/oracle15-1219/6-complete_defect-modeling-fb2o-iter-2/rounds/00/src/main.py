"""Program entry point. Run from the project root with: python -m src.main"""
import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.cli import DataToolCLI  # noqa: E402


def main() -> None:
    DataToolCLI().run()


if __name__ == "__main__":
    main()
