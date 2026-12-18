"""Program entry point.

Run from the project root with:  python src/main.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ui.app import App  # noqa: E402


def main():
    try:
        App().run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出")


if __name__ == "__main__":
    main()
