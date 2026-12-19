"""Entry point of the command-line data preprocessing and analysis tool."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cli import run_app  # noqa: E402


if __name__ == "__main__":
    run_app()
