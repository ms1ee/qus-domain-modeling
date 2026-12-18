"""Entry point: interactive command-line data preprocessing and analysis tool."""
from models import Menu, MenuItem
from sections import SECTION_HANDLERS
from session import AppState
from ui import (
    ExitApplication,
    NavigateSignal,
    ask_choice,
    print_info,
    print_menu,
)

MAIN_MENU = Menu(
    title="数据预处理与分析工具 - 主菜单",
    items=[
        MenuItem(label="数据导入", command="1"),
        MenuItem(label="数据格式操作", command="2"),
        MenuItem(label="数据内容清洗", command="3"),
        MenuItem(label="统计分析", command="4"),
        MenuItem(label="数据拆分与导出", command="5"),
        MenuItem(label="操作历史", command="6"),
    ],
)


def run() -> None:
    state = AppState()
    pending = None
    print_info("欢迎使用命令行数据预处理与分析工具。")
    while True:
        try:
            if pending is None:
                print_menu(MAIN_MENU, back_label="退出程序")
                choice = ask_choice("请输入功能编号: ",
                                    ["0"] + [item.command for item in MAIN_MENU.items])
            else:
                choice = pending
                pending = None
                label = next(item.label for item in MAIN_MENU.items if item.command == choice)
                print_info(f"直接切换到：{label}")
            if choice == "0":
                break
            SECTION_HANDLERS[choice](state)
        except NavigateSignal as signal:
            pending = signal.target
        except ExitApplication:
            break
        except (EOFError, KeyboardInterrupt):
            print_info("")
            break
    print_info("程序已退出，再见！")


if __name__ == "__main__":
    run()
