"""Program entry point for the board game battle and data statistics system."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data.database import DatabaseManager  # noqa: E402
from utils.config import ConfigManager  # noqa: E402
from ui.menu import MainMenu  # noqa: E402


def main():
    project_root = os.path.dirname(SRC_DIR)
    db_path = os.path.join(project_root, "data", "game_system.db")
    config = ConfigManager()
    db = DatabaseManager(db_path)
    try:
        MainMenu(db, config).run()
    finally:
        db.close()


if __name__ == "__main__":
    main()
