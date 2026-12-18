"""程序入口：启动命令行数据预处理与分析工具。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cli_utils import QuitProgram  # noqa: E402
from menus import run_app  # noqa: E402
from session import UserSession  # noqa: E402


def main() -> None:
    output_dir = os.path.join(os.getcwd(), "output")
    session = UserSession(output_dir=output_dir)
    print("欢迎使用数据预处理与分析工具（输入 m 返回主菜单，输入 q 退出程序）")
    try:
        run_app(session)
    except QuitProgram:
        pass
    except (EOFError, KeyboardInterrupt):
        print("\n检测到程序中断。")
    print("感谢使用，再见！")


if __name__ == "__main__":
    main()
