"""Entry point for the command line board game battle and data statistics system."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data.analytics import AnalyticsCenter  # noqa: E402
from data.database import DatabaseManager  # noqa: E402
from game.player import PlayerManager  # noqa: E402
from ui.menu import MainMenu  # noqa: E402
from utils.config import ConfigManager  # noqa: E402


def main():
    data_dir = os.path.join(PROJECT_ROOT, "data")
    db = DatabaseManager(os.path.join(data_dir, "board_game.db"))
    config = ConfigManager(os.path.join(data_dir, "config.json"))
    player_manager = PlayerManager(db)
    analytics = AnalyticsCenter(db)
    try:
        MainMenu(db, config, player_manager, analytics).run()
    finally:
        db.close()


if __name__ == "__main__":
    main()
