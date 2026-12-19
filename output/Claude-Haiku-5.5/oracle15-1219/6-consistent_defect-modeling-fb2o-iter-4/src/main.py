"""程序入口。

运行方式（在项目根目录下执行）：
    python -m src.main
也可以直接执行：
    python src/main.py
"""

import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from src.cli import run  # noqa: E402


if __name__ == "__main__":
    run()
