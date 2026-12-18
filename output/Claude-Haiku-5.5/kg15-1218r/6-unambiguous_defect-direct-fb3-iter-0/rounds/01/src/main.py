"""程序入口：命令行数据预处理与分析工具。运行方式：python src/main.py"""
from app_menus import MAIN_HANDLERS, print_main_menu
from cli_utils import NavigationRequest, ask
from state import AppState

VALID_KEYS = {"1", "2", "3", "4", "5", "6", "7"}


def main() -> None:
    state = AppState()
    pending = None
    print("欢迎使用命令行数据预处理与分析工具！")
    while True:
        try:
            if pending is not None:
                key, pending = pending, None
            else:
                print_main_menu(state)
                key = ask("请输入功能编号 (1-7)")
            if key in ("7", "q"):
                break
            if key == "m":
                continue
            if key == "h":
                key = "6"
            if key not in VALID_KEYS:
                print("输入无效：请输入 1 到 7 之间的功能编号。")
                continue
            MAIN_HANDLERS[key](state)
        except NavigationRequest as nav:
            pending = nav.target
        except KeyboardInterrupt:
            print("\n检测到中断，程序退出。")
            break
    print("感谢使用，再见！")


if __name__ == "__main__":
    main()
