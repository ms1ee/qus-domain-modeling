"""Program entry point: python src/main.py  (or python -m src.main from the project root)."""
from __future__ import annotations

import os
import sys
import warnings

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from cli import run  # noqa: E402


def main() -> int:
    warnings.filterwarnings("ignore", category=FutureWarning)
    warnings.filterwarnings("ignore", category=UserWarning, module="pandas")
    try:
        run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
