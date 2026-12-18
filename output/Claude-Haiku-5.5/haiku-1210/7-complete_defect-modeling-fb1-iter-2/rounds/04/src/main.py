"""Entry point of the board game battle and data statistics system."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data.database import DatabaseManager  # noqa: E402
from ui.menu import MainMenu  # noqa: E402
from utils.config import DEFAULT_DATA_DIR, ConfigManager  # noqa: E402


def main():
    os.makedirs(DEFAULT_DATA_DIR, exist_ok=True)
    config = ConfigManager()
    db = DatabaseManager(os.path.join(DEFAULT_DATA_DIR, "battles.db"))
    menu = MainMenu(db, config)
    try:
        menu.run()
    except (KeyboardInterrupt, EOFError):
        print("\n系统已退出。")
    finally:
        db.close()


if __name__ == "__main__":
    main()
