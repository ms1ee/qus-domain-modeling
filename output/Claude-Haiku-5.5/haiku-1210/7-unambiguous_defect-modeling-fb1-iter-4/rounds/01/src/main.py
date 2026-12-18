"""Program entry point for the board game battle and statistics system."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from app.menu import Lobby  # noqa: E402


def main():
    lobby = Lobby()
    try:
        lobby.run()
    except KeyboardInterrupt:
        print("\n程序已中断，退出。")


if __name__ == "__main__":
    main()
