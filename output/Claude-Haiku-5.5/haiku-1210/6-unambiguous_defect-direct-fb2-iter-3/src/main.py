"""程序入口：命令行数据预处理与分析工具。"""
import os
import sys

# 保证无论以 `python src/main.py` 还是 `python -m src.main` 方式运行，都能正确导入同目录模块
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import menus  # noqa: E402
import utils  # noqa: E402
from app_state import AppState  # noqa: E402


def main() -> None:
    state = AppState()
    utils.print_title("欢迎使用命令行数据预处理与分析工具")
    target = menus.MENU
    try:
        while True:
            if target == menus.MENU:
                target = menus.main_menu(state)
            if target == menus.EXIT:
                break
            target = menus.run_feature(target, state)
    except (KeyboardInterrupt, EOFError):
        print("\n检测到退出指令。")
    print("程序已退出。")


if __name__ == "__main__":
    main()
