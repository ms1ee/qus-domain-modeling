"""程序入口：命令行数据预处理与分析工具。

运行方式（在项目根目录下）：
    python src/main.py
或
    python -m src.main
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from menu import run_app  # noqa: E402
from session import Session  # noqa: E402


def main() -> None:
    print("欢迎使用命令行数据预处理与分析工具")
    session = Session()
    try:
        run_app(session)
    except (KeyboardInterrupt, EOFError):
        print("\n检测到中断，程序已退出。")
    print("再见！")


if __name__ == "__main__":
    main()
