"""程序入口：主菜单与功能调度。运行方式：python src/main.py"""

from features import (
    MAIN_MENU_ITEMS, AppState, run_cleaning_module, run_data_import, run_format_module,
    run_history_module, run_split_module, run_stats_module,
)
from validators import BackToMenu, ExitProgram, ask

MODULE_RUNNERS = {
    "1": run_data_import,
    "2": run_format_module,
    "3": run_cleaning_module,
    "4": run_stats_module,
    "5": run_split_module,
    "6": run_history_module,
}


def print_main_menu(state: AppState) -> None:
    print()
    print("#" * 60)
    print("  命令行数据预处理与分析工具 —— 主菜单")
    print("#" * 60)
    for key, label in MAIN_MENU_ITEMS.items():
        print(f"  {key}. {label}")
    print("  0. 退出程序")
    if state.file_path:
        print(f"  当前文件：{state.file_path}；当前工作表：{state.current_sheet}")


def main() -> None:
    state = AppState()
    print("欢迎使用命令行数据预处理与分析工具。")
    print("提示：输入 /m 可随时返回主菜单，输入 /q 退出程序。")
    pending = None
    while True:
        try:
            if pending is None:
                print_main_menu(state)
                choice = ask("请选择功能编号：")
                if choice == "0":
                    break
                if choice not in MAIN_MENU_ITEMS:
                    print("输入无效：请输入主菜单中的功能编号。")
                    continue
            else:
                choice = pending
                pending = None
            pending = MODULE_RUNNERS[choice](state)
        except BackToMenu:
            pending = None
        except ExitProgram:
            break
        except (KeyboardInterrupt, EOFError):
            print()
            break
    print("程序已退出，再见。")


if __name__ == "__main__":
    main()
