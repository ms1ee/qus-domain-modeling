"""程序入口：主菜单与功能切换循环。"""
from menus import (menu_analysis, menu_cleaning, menu_export, menu_format,
                   menu_history, menu_import)
from state import SessionState
from utils import ExitRequest, ask, print_error, print_title

MODULES = {
    "1": ("数据导入", menu_import),
    "2": ("数据格式操作", menu_format),
    "3": ("数据内容清洗", menu_cleaning),
    "4": ("统计分析", menu_analysis),
    "5": ("数据拆分与导出", menu_export),
    "6": ("历史记录", menu_history),
}


def print_main_menu():
    print_title("命令行数据预处理与分析工具 - 主菜单")
    for key, (label, _) in MODULES.items():
        print(f"  {key}. {label}")
    print("  0. 退出程序")


def main():
    state = SessionState()
    pending = None
    print("欢迎使用命令行数据预处理与分析工具！")
    try:
        while True:
            if pending is None:
                print_main_menu()
                choice = ask("请输入功能编号: ")
            else:
                choice = pending
                pending = None
            if choice == "0":
                break
            if choice not in MODULES:
                print_error("无效的功能编号，请输入 0 到 6 之间的数字。")
                continue
            result = MODULES[choice][1](state)
            if result == "exit":
                break
            if result in MODULES:
                pending = result
    except ExitRequest:
        pass
    print("感谢使用，再见！")


if __name__ == "__main__":
    main()
