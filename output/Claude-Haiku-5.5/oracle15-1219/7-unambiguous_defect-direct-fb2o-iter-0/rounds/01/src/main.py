"""Entry point of the Command Line Board Game Battle and Data Statistics System."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from ui.lobby import Lobby  # noqa: E402


def main():
    lobby = Lobby()
    try:
        lobby.run()
    except (KeyboardInterrupt, EOFError):
        print("\n检测到异常退出，未完成对局已自动保存。")
    finally:
        lobby.close()


if __name__ == "__main__":
    main()
