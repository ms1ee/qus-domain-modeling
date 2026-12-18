"""程序入口：python -m src.main（在项目根目录执行）或 python src/main.py。"""
import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.cli import run  # noqa: E402


def main():
    run()


if __name__ == "__main__":
    main()
