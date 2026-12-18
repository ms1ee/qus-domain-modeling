"""程序入口：主菜单显示与功能调度。

运行方式：python src/main.py
"""
from __future__ import annotations

import os
import sys
from typing import Optional

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from cli_utils import InputCancelled, NavSignal, ask_int, print_title  # noqa: E402
from menus import MENU_FUNCTIONS  # noqa: E402
from state import AppState  # noqa: E402

MAIN_MENU = [
    (1, "数据导入"),
    (2, "数据格式操作"),
    (3, "数据内容清洗"),
    (4, "统计分析"),
    (5, "数据拆分与导出"),
    (6, "历史记录"),
]


def show_main_menu() -> int:
    print_title("数据预处理与分析工具 - 主菜单")
    for number, label in MAIN_MENU:
        print(f"  {number}. {label}")
    print("  0. 退出程序")
    print("提示：任意菜单中输入 /数字 可直接切换功能（如 /3）；输入 q 可取消当前操作。")
    return ask_int("请选择功能编号", min_value=0, max_value=len(MAIN_MENU))


def main() -> None:
    state = AppState()
    pending: Optional[int] = None
    while True:
        try:
            if pending is None:
                choice = show_main_menu()
            else:
                choice, pending = pending, None
            if choice == 0:
                print("感谢使用，再见！")
                break
            MENU_FUNCTIONS[choice](state)
        except NavSignal as signal:
            pending = signal.target if signal.target != 0 else None
        except InputCancelled:
            print("已取消当前操作。")
            pending = None
        except (EOFError, KeyboardInterrupt):
            print("\n程序已退出。")
            break


if __name__ == "__main__":
    main()
