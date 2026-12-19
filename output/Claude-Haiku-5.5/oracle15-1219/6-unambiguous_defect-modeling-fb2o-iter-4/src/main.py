"""程序入口：将 src 目录加入模块搜索路径并启动交互式命令行界面。"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli import App  # noqa: E402


def main():
    App().run()


if __name__ == "__main__":
    main()
