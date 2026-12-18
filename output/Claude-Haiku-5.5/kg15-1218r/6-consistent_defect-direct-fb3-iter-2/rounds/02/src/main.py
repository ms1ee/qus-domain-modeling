"""程序入口：命令行数据预处理与分析工具。"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cli import App  # noqa: E402


def main():
    try:
        App().run()
    except KeyboardInterrupt:
        print("\n程序已被用户中断。")
    except SystemExit as exc:
        print(exc)


if __name__ == "__main__":
    main()
