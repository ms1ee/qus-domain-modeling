"""Entry point: command line board game battle and data statistics system."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from game.lobby import Lobby  # noqa: E402


def main():
    try:
        Lobby().run()
    except (KeyboardInterrupt, EOFError):
        print("\n系统已退出。")


if __name__ == "__main__":
    main()
