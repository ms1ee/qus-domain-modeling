"""程序入口：启动命令行数据预处理与分析工具。

运行方式：python src/main.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from menus import run_app  # noqa: E402


if __name__ == "__main__":
    run_app()
