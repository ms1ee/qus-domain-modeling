"""Entry point: Command Line Board Game Battle and Data Statistics System."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(SRC_DIR)
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data.analytics import AnalyticsCenter  # noqa: E402
from data.database import DatabaseManager  # noqa: E402
from game.player import PlayerManager  # noqa: E402
from ui.menu import MainMenu  # noqa: E402
from utils.config import ConfigManager  # noqa: E402

DB_FILE = os.path.join(PROJECT_DIR, "battle_data.db")
CONFIG_FILE = os.path.join(PROJECT_DIR, "config.json")


def main():
    config = ConfigManager(CONFIG_FILE)
    db = DatabaseManager(DB_FILE)
    try:
        menu = MainMenu(db, config, PlayerManager(db), AnalyticsCenter(db))
        menu.run()
    except (KeyboardInterrupt, EOFError):
        print("\n系统已退出。")
    finally:
        db.close()


if __name__ == "__main__":
    main()
