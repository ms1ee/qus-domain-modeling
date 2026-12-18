"""程序入口。可使用 `python src/main.py` 或 `python -m src.main` 运行。"""

import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from src.cli import run  # noqa: E402


def main() -> None:
    run()


if __name__ == "__main__":
    main()
