"""程序入口：python src/main.py 或 python -m src.main 均可运行。"""
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from cli import run_app  # noqa: E402


def main():
    run_app()


if __name__ == "__main__":
    main()
