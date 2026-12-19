"""Entry point: python src/main.py"""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from app.menu import Application  # noqa: E402


def main():
    app = Application()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\n检测到中断，正在保存配置并退出...")
        app.shutdown()


if __name__ == "__main__":
    main()
