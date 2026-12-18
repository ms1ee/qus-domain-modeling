"""Entry point of the Command Line Board Game Battle and Data Statistics System."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from ui.console import InputClosed  # noqa: E402
from ui.lobby import Lobby  # noqa: E402


def main():
    lobby = None
    exit_code = 0
    try:
        lobby = Lobby()
        lobby.run()
    except (InputClosed, KeyboardInterrupt):
        print("\n检测到程序中断，当前对局进度已保存。")
    except Exception as error:  # keep unexpected failures readable
        print(f"系统错误：{error}")
        exit_code = 1
    finally:
        if lobby is not None:
            lobby.shutdown()
    print("感谢使用，再见！")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
