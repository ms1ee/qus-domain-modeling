"""程序入口。运行方式：python src/main.py 或 python -m src.main（在项目根目录下）。"""

import os
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from src.cli import run_app  # noqa: E402


def main():
    run_app()


if __name__ == "__main__":
    main()
