"""程序入口：在项目根目录执行 `python -m src.main`，也可直接执行 `python src/main.py`。"""
from __future__ import annotations

import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.menu import run  # noqa: E402


def main() -> None:
    run()


if __name__ == "__main__":
    main()
