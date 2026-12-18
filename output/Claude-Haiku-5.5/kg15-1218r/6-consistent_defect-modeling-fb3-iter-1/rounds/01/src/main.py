"""程序入口：启动交互式命令行菜单。"""
import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.io_utils import QuitApp  # noqa: E402
from src.menu import run  # noqa: E402


def main() -> None:
    try:
        run()
    except QuitApp:
        print("已退出程序。")
    except (EOFError, KeyboardInterrupt):
        print("\n程序已终止。")


if __name__ == "__main__":
    main()
