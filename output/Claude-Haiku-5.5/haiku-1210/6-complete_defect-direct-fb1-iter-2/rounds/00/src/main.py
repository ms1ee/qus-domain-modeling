"""Program entry point: main menu loop with direct module switching."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from menus import (  # noqa: E402
    menu_cleaning,
    menu_export,
    menu_format,
    menu_history,
    menu_import,
    menu_statistics,
)
from state import AppState  # noqa: E402
from utils import NavigateRequest, ReturnToMain, prompt_int  # noqa: E402

MODULES = [
    (1, "数据导入", menu_import),
    (2, "数据格式操作", menu_format),
    (3, "数据内容清洗", menu_cleaning),
    (4, "统计分析", menu_statistics),
    (5, "数据拆分与导出", menu_export),
    (6, "操作历史", menu_history),
]
MODULE_MAP = {number: func for number, _, func in MODULES}


def print_main_menu() -> None:
    print("\n==================== 主菜单 ====================")
    for number, label, _ in MODULES:
        print(f"{number}. {label}")
    print("0. 退出程序")
    print("提示：子菜单中输入 m 返回主菜单，输入 g1~g6 可直接切换到对应功能。")


def main() -> int:
    state = AppState()
    print("欢迎使用命令行数据预处理与分析工具！")
    target = None
    while True:
        try:
            if target is None:
                print_main_menu()
                target = prompt_int("请选择功能编号: ", 0, len(MODULES))
                if target == 0:
                    print("感谢使用，再见！")
                    return 0
            MODULE_MAP[target](state)
            target = None
        except NavigateRequest as nav:
            target = nav.target
        except ReturnToMain:
            target = None
        except (EOFError, KeyboardInterrupt):
            print("\n程序已退出。")
            return 0


if __name__ == "__main__":
    sys.exit(main())
