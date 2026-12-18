"""程序入口：支持 `python -m src.main` 或 `python src/main.py` 两种方式启动。"""

import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from src.app import run  # noqa: E402


if __name__ == "__main__":
    run()
