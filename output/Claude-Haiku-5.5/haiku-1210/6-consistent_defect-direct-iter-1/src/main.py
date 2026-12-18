"""程序入口：启动命令行数据预处理与分析工具。"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cli import App  # noqa: E402


def main():
    try:
        App().run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")


if __name__ == "__main__":
    main()
