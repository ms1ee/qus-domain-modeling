"""Program entry point for the board game battle and statistics system."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from ui.lobby import App  # noqa: E402


def main():
    try:
        app = App()
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")


if __name__ == "__main__":
    main()
