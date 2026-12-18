"""程序入口：启动命令行数据预处理与分析工具。"""

import os
import sys

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from app import App  # noqa: E402


def main() -> None:
    try:
        App(output_dir=os.path.join(os.getcwd(), "output")).run()
    except (EOFError, KeyboardInterrupt):
        print("\n程序已退出。")


if __name__ == "__main__":
    main()
