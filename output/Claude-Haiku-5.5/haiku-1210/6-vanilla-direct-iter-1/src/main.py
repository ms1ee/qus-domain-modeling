"""Entry point: interactive main menu and module dispatch."""

import sys

import menus
from cli_utils import JUMP_TARGETS, BackSignal, JumpSignal, ask
from session import Session

MENU_ITEMS = [
    ("import", "数据导入"),
    ("format", "数据格式操作"),
    ("clean", "数据内容清洗"),
    ("stats", "统计分析"),
    ("export", "数据拆分与导出"),
    ("history", "操作历史"),
]

HANDLERS = {
    "import": menus.import_menu,
    "format": menus.format_menu,
    "clean": menus.clean_menu,
    "stats": menus.stats_menu,
    "export": menus.export_menu,
    "history": menus.history_menu,
}


def show_main_menu(session):
    print("\n==============================")
    print("   命令行数据预处理与分析工具")
    print("==============================")
    if session.has_data():
        df = session.df
        print(f"当前工作表：{session.active_sheet}，记录数：{len(df)}，字段数：{df.shape[1]}")
    else:
        print("当前未加载任何数据。")
    for index, (_, label) in enumerate(MENU_ITEMS, 1):
        print(f"{index}. {label}")
    print("0. 退出程序")
    print("提示：任意菜单中输入 @编号 可直接跳转到对应功能（如 @4），输入 b 返回上一级。")


def main():
    session = Session()
    target = None
    while True:
        try:
            if target is None:
                show_main_menu(session)
                choice = ask("请选择功能编号：")
                if choice == "0":
                    print("感谢使用，再见！")
                    return 0
                if choice in JUMP_TARGETS:
                    target = JUMP_TARGETS[choice]
                    continue
                print("无效的功能编号，请输入菜单中的数字。")
                continue
            HANDLERS[target](session)
            target = None
        except JumpSignal as signal:
            target = signal.target
        except BackSignal:
            target = None
        except (EOFError, KeyboardInterrupt):
            print("\n程序已退出。")
            return 0


if __name__ == "__main__":
    sys.exit(main())
