"""Entry point: command-line data preprocessing and analysis tool."""
import sys

import menus
from utils import BackToMainMenu, ExitProgram, SwitchFunction, print_error, read_input


def show_main_menu() -> None:
    print("\n" + "=" * 52)
    print("  命令行数据预处理与分析工具 - 主菜单")
    print("=" * 52)
    for number, label, _ in menus.MAIN_MENU:
        print(f"  {number}. {label}")
    print("  0. 退出程序")
    print("  提示：在任意子菜单输入 q 返回主菜单，输入 f<功能编号> 直接切换功能")


def main() -> int:
    state = menus.AppState()
    handlers = {number: handler for number, _, handler in menus.MAIN_MENU}
    pending = None
    print("欢迎使用命令行数据预处理与分析工具。")
    try:
        while True:
            if pending is None:
                show_main_menu()
                text = read_input("请选择功能编号：", allow_nav=False)
                if text == "0":
                    break
                if not (text.isdigit() and int(text) in handlers):
                    print_error("无效的功能编号，请输入主菜单中列出的编号。")
                    continue
                number = int(text)
            else:
                number, pending = pending, None
            try:
                handlers[number](state)
            except BackToMainMenu:
                continue
            except SwitchFunction as switch:
                if switch.number in handlers:
                    pending = switch.number
                else:
                    print_error("无效的功能编号，请输入主菜单中列出的编号。")
    except ExitProgram:
        pass
    print("感谢使用，程序已退出。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
