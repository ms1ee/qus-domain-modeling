"""程序入口：python -m src.main 或 python src/main.py 启动交互式命令行工具。"""
import os
import sys

try:
    from .cli import App
except ImportError:
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from src.cli import App


def main():
    App().run()


if __name__ == "__main__":
    main()
