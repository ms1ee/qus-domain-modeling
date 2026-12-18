"""Application entry point for the board game battle system."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data.database import DatabaseManager  # noqa: E402
from ui.menu import MainMenu  # noqa: E402
from utils.config import DEFAULT_DB_PATH, ConfigManager  # noqa: E402


def main():
    config_manager = ConfigManager()
    db_manager = DatabaseManager(DEFAULT_DB_PATH)
    try:
        MainMenu(db_manager, config_manager).run()
    except KeyboardInterrupt:
        print("\n程序已退出。")
    finally:
        db_manager.close()


if __name__ == "__main__":
    main()
