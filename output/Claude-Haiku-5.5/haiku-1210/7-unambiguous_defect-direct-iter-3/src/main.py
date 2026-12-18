"""Program entry point for the board game battle and statistics system."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from ui.menus import MainMenu  # noqa: E402

DEFAULT_DB_PATH = os.path.join(_SRC_DIR, "..", "data", "battle_records.db")


def main():
    db_path = os.path.normpath(DEFAULT_DB_PATH)
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    menu = MainMenu(db_path)
    try:
        menu.run()
    except (KeyboardInterrupt, EOFError):
        print("\n检测到异常退出，正在保存对局数据...")
    finally:
        menu.close()


if __name__ == "__main__":
    main()
