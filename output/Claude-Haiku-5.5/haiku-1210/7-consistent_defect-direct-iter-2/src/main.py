"""Program entry point for the board game battle and statistics system."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from app import GameApp  # noqa: E402


def main():
    app = GameApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\n检测到中断，正在保存数据并退出。")
    finally:
        app.shutdown()


if __name__ == "__main__":
    main()
