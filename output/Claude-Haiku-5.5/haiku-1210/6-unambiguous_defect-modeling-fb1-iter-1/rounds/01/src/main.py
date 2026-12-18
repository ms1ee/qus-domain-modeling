"""程序入口：启动命令行数据预处理与分析工具。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import App  # noqa: E402


def main():
    base_dir = os.getcwd()
    App(base_dir).run()


if __name__ == "__main__":
    main()
