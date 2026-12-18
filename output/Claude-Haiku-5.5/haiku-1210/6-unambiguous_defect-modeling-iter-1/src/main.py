"""程序入口：主菜单、模块切换与全局异常处理。"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app_state import AppState  # noqa: E402
from cli_utils import MODULE_KEYS, MenuJump, ask_menu  # noqa: E402
import menus  # noqa: E402

MODULE_LABELS = [
    "数据导入",
    "数据格式操作",
    "数据内容清洗",
    "统计分析",
    "数据拆分与导出",
    "操作历史",
]

MENU_FUNCS = {
    "import": menus.menu_import,
    "format": menus.menu_format,
    "clean": menus.menu_clean,
    "analysis": menus.menu_analysis,
    "export": menus.menu_export,
    "history": menus.menu_history,
}


def main() -> None:
    state = AppState()
    print("欢迎使用命令行数据预处理与分析工具")
    target = None
    while True:
        try:
            if target is None:
                choice = ask_menu("主菜单", MODULE_LABELS, zero_text="退出程序")
                if choice == 0:
                    break
                key = MODULE_KEYS[choice - 1]
            else:
                key = target
            target = None
            state.session.current_menu = key
            MENU_FUNCS[key](state)
        except MenuJump as jump:
            if jump.target == "quit":
                break
            if jump.target in MENU_FUNCS:
                target = jump.target
        except KeyboardInterrupt:
            print("\n程序已中断。")
            break
    print("感谢使用，再见！")


if __name__ == "__main__":
    main()
