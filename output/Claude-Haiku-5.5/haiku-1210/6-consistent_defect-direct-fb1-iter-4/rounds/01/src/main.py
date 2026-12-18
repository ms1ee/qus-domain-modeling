"""程序入口。可通过 `python -m src.main` 或 `python src/main.py` 运行。"""

import os
import sys

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from src.cli import run  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(run())
