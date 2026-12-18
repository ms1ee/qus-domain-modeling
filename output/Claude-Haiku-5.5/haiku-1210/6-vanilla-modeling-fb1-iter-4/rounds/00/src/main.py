"""Entry point of the command-line data preprocessing and analysis tool.

Run with:  python src/main.py
"""
from __future__ import annotations

import sys

import menus
from app_state import AppState
from cli_utils import ask, ask_yes_no

MAIN_MENU_ITEMS = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "历史记录"),
]


def print_main_menu() -> None:
    print("\n" + "=" * 44)
    print("        数据预处理与分析工具 - 主菜单")
    print("=" * 44)
    for key, label in MAIN_MENU_ITEMS:
        print(f"  {key}. {label}")
    print("  0. 退出程序")


def main() -> int:
    state = AppState()
    pending: str | None = None
    print("欢迎使用命令行数据预处理与分析工具。")
    try:
        while True:
            if pending is None:
                print_main_menu()
                choice = ask("请输入主菜单编号").strip()
                if choice not in menus.MAIN_KEYS:
                    print("输入无效：请输入主菜单中列出的编号。")
                    continue
            else:
                choice = pending
                pending = None

            if choice == "0":
                if ask_yes_no("确认退出程序吗", False):
                    print("感谢使用，再见！")
                    return 0
                continue

            pending = menus.MAIN_RUNNERS[choice](state)
    except (EOFError, KeyboardInterrupt):
        print("\n程序已退出。")
        return 0


if __name__ == "__main__":
    sys.exit(main())
