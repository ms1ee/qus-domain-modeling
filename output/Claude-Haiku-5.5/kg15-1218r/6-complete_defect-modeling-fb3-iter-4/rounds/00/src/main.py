"""命令行程序入口：主菜单、功能切换与全局导航。

运行方式：python src/main.py
"""
import menus
from cli_utils import (
    BackToMain, ExitProgram, JumpTo, ask, ask_yes_no, print_error,
)
from session import Session

MAIN_MENU = [
    ("数据导入", menus.menu_data_import),
    ("数据格式操作", menus.menu_data_format),
    ("数据内容清洗", menus.menu_data_clean),
    ("统计分析", menus.menu_analysis),
    ("数据拆分与导出", menus.menu_export),
    ("历史记录", menus.menu_history),
]


def show_main_menu(session):
    print("\n==============================================")
    print("        数据预处理与分析工具 · 主菜单")
    print("==============================================")
    for i, (label, _) in enumerate(MAIN_MENU, 1):
        print(f"{i}. {label}")
    print("0. 退出程序")
    if session.data is not None:
        print(f"当前数据：{session.current_sheet}（{len(session.data)} 行 x "
              f"{session.data.shape[1]} 列）")
    else:
        print("当前数据：未加载")
    print("提示：子菜单中输入 /m 返回主菜单，输入 /1~/6 直接切换功能，/q 退出程序")


def dispatch(session, index):
    """执行指定编号的功能，支持功能之间直接跳转。"""
    while index is not None:
        label, handler = MAIN_MENU[index - 1]
        session.current_function = label
        try:
            handler(session)
            index = None
        except JumpTo as jump:
            index = jump.target
        except BackToMain:
            index = None
        except ValueError as exc:
            print_error(str(exc))
            index = None


def main():
    session = Session()
    print("欢迎使用数据预处理与分析工具（支持 .xlsx / .xls）。")
    try:
        while True:
            show_main_menu(session)
            session.current_function = "主菜单"
            try:
                choice = ask("请输入功能编号: ")
            except JumpTo as jump:
                dispatch(session, jump.target)
                continue
            except BackToMain:
                continue
            if choice == "0":
                if ask_yes_no("确认退出程序？", default=True):
                    break
                continue
            if choice.isdigit() and 1 <= int(choice) <= len(MAIN_MENU):
                dispatch(session, int(choice))
            else:
                print_error("请输入主菜单中的有效编号（0-6）。")
    except ExitProgram:
        pass
    print("感谢使用，再见！")


if __name__ == "__main__":
    main()
