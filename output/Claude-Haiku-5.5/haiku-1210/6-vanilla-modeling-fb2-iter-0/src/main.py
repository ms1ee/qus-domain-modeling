"""程序入口：数据预处理与分析命令行工具。

运行方式：python src/main.py
"""
from app_state import AppState
from menus import (cleaning_menu, export_menu, format_menu, history_menu,
                   import_menu, stats_menu)
from utils import NavigationSignal, prompt_int

MENU_ITEMS = [
    ("数据导入", import_menu),
    ("数据格式操作", format_menu),
    ("数据内容清洗", cleaning_menu),
    ("统计分析", stats_menu),
    ("数据拆分与导出", export_menu),
    ("操作历史", history_menu),
]


def show_main_menu(state: AppState) -> None:
    print("\n" + "=" * 56)
    print("  数据预处理与分析工具 - 主菜单")
    print("=" * 56)
    if state.workbook is not None:
        print(f"  当前文件：{state.workbook.fileName}")
    if state.working_df is not None:
        print(f"  当前工作数据集：{state.working_name}"
              f"（{len(state.working_df)} 行 × {state.working_df.shape[1]} 列）")
    else:
        print("  当前工作数据集：未选择")
    for i, (label, _) in enumerate(MENU_ITEMS, 1):
        print(f"  {i}. {label}")
    print("  0. 退出程序")
    print("  提示：可随时输入 m 返回主菜单，q 退出程序")


def run(state: AppState) -> None:
    target = None
    while True:
        if target is None:
            show_main_menu(state)
            try:
                target = prompt_int("请选择功能编号: ", min_value=0, max_value=len(MENU_ITEMS))
            except NavigationSignal as sig:
                target = sig.target
                if target == "main":
                    target = None
                    continue
            if target == 0 or target == "quit":
                break
        if not isinstance(target, int) or not 1 <= target <= len(MENU_ITEMS):
            print("输入无效：没有该功能编号，请重新选择。")
            target = None
            continue
        label, func = MENU_ITEMS[target - 1]
        state.session.currentMenu = label
        target = None
        try:
            func(state)
        except NavigationSignal as sig:
            if sig.target == "quit":
                break
            target = None if sig.target == "main" else sig.target


def main() -> None:
    state = AppState()
    print("欢迎使用数据预处理与分析工具（输入 m 返回主菜单，q 退出程序）。")
    try:
        run(state)
    except (KeyboardInterrupt, EOFError):
        print("\n检测到退出信号，程序已结束。")
    print("感谢使用，再见！")


if __name__ == "__main__":
    main()
