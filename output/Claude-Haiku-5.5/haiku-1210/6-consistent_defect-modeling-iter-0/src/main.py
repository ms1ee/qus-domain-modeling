"""程序入口。运行方式：在项目根目录执行 python -m src.main"""

import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.cli import App


def main():
    try:
        App().run()
    except KeyboardInterrupt:
        print("\n程序已中断。")


if __name__ == "__main__":
    main()
