"""Program entry point."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from app import App  # noqa: E402


def main():
    try:
        App().run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出，未完成的对局进度已保存。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
