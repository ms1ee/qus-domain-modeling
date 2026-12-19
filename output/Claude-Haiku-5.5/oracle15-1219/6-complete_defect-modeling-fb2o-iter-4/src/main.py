"""Program entry point: main menu and function dispatch.

Run with:  python src/main.py
"""

import cli_utils as ui
import menus
from app_state import AppState

MAIN_MENU = [
    ("数据导入", "import"),
    ("数据格式操作", "format"),
    ("数据内容清洗", "clean"),
    ("统计分析", "stats"),
    ("数据拆分与导出", "export"),
    ("操作历史记录", "history"),
]

ACTIONS = {
    "import": menus.import_menu,
    "format": menus.format_menu,
    "clean": menus.clean_menu,
    "stats": menus.stats_menu,
    "export": menus.export_menu,
    "history": menus.history_menu,
}


def run():
    state = AppState()
    print("欢迎使用命令行数据预处理与分析工具。")
    pending = None
    while True:
        try:
            if pending is None:
                choice = ui.ask_menu_choice(
                    "主菜单",
                    [label for label, _ in MAIN_MENU],
                    back_label="退出程序",
                )
                if choice == 0:
                    break
                pending = MAIN_MENU[choice - 1][1]
            ACTIONS[pending](state)
            pending = None
        except ui.JumpTo as jump:
            pending = jump.target
        except ui.BackToMain:
            pending = None
        except ui.QuitProgram:
            break
        except (EOFError, KeyboardInterrupt):
            print("\n程序已退出。")
            break
        except Exception as exc:
            print(f"发生未预期的错误：{exc}")
            pending = None
    print("感谢使用，再见！")


if __name__ == "__main__":
    run()
