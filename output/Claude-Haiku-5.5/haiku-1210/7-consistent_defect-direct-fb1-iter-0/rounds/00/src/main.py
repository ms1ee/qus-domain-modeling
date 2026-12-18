"""Application entry point for the board game battle and statistics system."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from data.database import DatabaseManager  # noqa: E402
from ui.menu import MainMenu  # noqa: E402
from utils.config import ConfigManager, DEFAULT_DB_PATH  # noqa: E402


def main():
    config_manager = ConfigManager()
    db_manager = DatabaseManager(DEFAULT_DB_PATH)
    try:
        menu = MainMenu(db_manager, config_manager)
        menu.run()
    finally:
        db_manager.close()


if __name__ == "__main__":
    main()
