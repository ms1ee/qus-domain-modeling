"""Program entry point: main menu loop."""

import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.cli_utils import QuitProgram, ReturnToMain, ask_int, print_title  # noqa: E402
from src.menu import HISTORY_FILE, MAIN_MENU, Session, run_module  # noqa: E402


def main() -> None:
    session = Session()
    try:
        while True:
            print_title("命令行数据预处理与分析工具")
            for i, (_, label) in enumerate(MAIN_MENU, 1):
                print(f"  {i}. {label}")
            print("  0. 退出程序")
            try:
                choice = ask_int("请选择功能编号 (0-{}): ".format(len(MAIN_MENU)), 0, len(MAIN_MENU))
            except ReturnToMain:
                continue
            if choice == 0:
                break
            target = MAIN_MENU[choice - 1][0]
            while target is not None:
                try:
                    target = run_module(session, target)
                except ReturnToMain:
                    target = None
    except QuitProgram:
        pass
    except (EOFError, KeyboardInterrupt):
        print()
    finally:
        if session.history.entries:
            try:
                session.history.save(HISTORY_FILE)
                print(f"操作历史已自动保存：{HISTORY_FILE}")
            except OSError as exc:
                print(f"历史记录自动保存失败：{exc}")
    print("程序已退出。")


if __name__ == "__main__":
    main()
