"""程序入口：在项目根目录执行 `python -m src.main` 或 `python src/main.py`。"""

import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.cli import run  # noqa: E402

if __name__ == "__main__":
    run()
