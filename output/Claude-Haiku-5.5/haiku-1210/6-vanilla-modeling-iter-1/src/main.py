"""Entry point for the command-line data preprocessing and analysis tool."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cli import run  # noqa: E402


def main() -> None:
    run()


if __name__ == "__main__":
    main()
