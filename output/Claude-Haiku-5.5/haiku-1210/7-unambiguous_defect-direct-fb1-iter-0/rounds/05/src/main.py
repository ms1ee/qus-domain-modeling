"""Program entry point for the board game battle and statistics system."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import App  # noqa: E402


def main():
    app = App()
    try:
        app.run()
    except KeyboardInterrupt:
        print("\n程序已中断，对局进度已保存（如有）。")
    finally:
        app.db.close()


if __name__ == "__main__":
    main()
