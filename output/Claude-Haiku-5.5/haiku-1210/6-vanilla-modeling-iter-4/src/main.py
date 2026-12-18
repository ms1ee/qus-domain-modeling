"""Program entry point: python src/main.py"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cli import run  # noqa: E402
from history import OperationHistory  # noqa: E402
from session import Session  # noqa: E402
from utils import ExitProgram, print_info  # noqa: E402


def main() -> None:
    output_dir = os.path.join(os.getcwd(), "output")
    session = Session(output_dir=output_dir, history=OperationHistory(output_dir))
    try:
        run(session)
    except ExitProgram:
        print_info("\n程序已退出。")


if __name__ == "__main__":
    main()
