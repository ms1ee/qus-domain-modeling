"""程序入口：命令行主菜单。运行方式：python src/main.py 或 python -m src.main"""

import os
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from src import menus  # noqa: E402
from src.cli_utils import (  # noqa: E402
    NAV_HINT,
    JumpTo,
    ReturnToMain,
    ask_choice,
    print_error,
)
from src.state import Session  # noqa: E402

MAIN_OPTIONS = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "历史记录"),
    ("0", "退出程序"),
]

HANDLERS = {
    "1": menus.import_menu,
    "2": menus.format_menu,
    "3": menus.clean_menu,
    "4": menus.stats_menu,
    "5": menus.export_menu,
    "6": menus.history_menu,
}


def run():
    session = Session()
    print("=" * 50)
    print("欢迎使用命令行数据预处理与分析工具")
    print(NAV_HINT)
    print("=" * 50)
    choice = None
    while True:
        try:
            if choice is None:
                print("\n========== 主菜单 ==========")
                choice = ask_choice("请输入功能编号：", MAIN_OPTIONS)
            if choice == "0":
                break
            handler = HANDLERS.get(choice)
            if handler is None:
                print_error("无效的功能编号。")
                choice = None
                continue
            handler(session)
            choice = None
        except ReturnToMain:
            choice = None
        except JumpTo as jump:
            choice = jump.target
        except (EOFError, KeyboardInterrupt):
            print("\n已退出程序。")
            return
    print("感谢使用，再见！")


if __name__ == "__main__":
    run()
