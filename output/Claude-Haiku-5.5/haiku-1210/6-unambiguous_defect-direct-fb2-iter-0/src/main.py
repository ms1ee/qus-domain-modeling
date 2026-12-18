"""Program entry point for the command-line data preprocessing and analysis tool."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import cli  # noqa: E402
import state  # noqa: E402


def main():
    session = state.Session()
    print("欢迎使用命令行数据预处理与分析工具。")
    try:
        cli.run(session)
    except (KeyboardInterrupt, EOFError):
        print("\n程序已中断退出。")


if __name__ == "__main__":
    main()
