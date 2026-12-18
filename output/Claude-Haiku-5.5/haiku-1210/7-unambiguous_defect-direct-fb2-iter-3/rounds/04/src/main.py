"""Program entry point for the board game battle and data statistics system."""
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from ui.app import GameApp  # noqa: E402


def main():
    try:
        app = GameApp()
        app.run()
    except (EOFError, KeyboardInterrupt):
        print("\n程序已中断，未完成的对局已自动保存，下次可在'继续对局'中恢复。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
