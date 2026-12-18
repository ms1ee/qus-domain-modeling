"""Entry point for the command line board game battle and data statistics system."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data.analytics import AnalyticsCenter  # noqa: E402
from data.database import DatabaseManager  # noqa: E402
from game.lobby import Lobby  # noqa: E402
from game.player import PlayerManager  # noqa: E402
from utils.config import DEFAULT_DB_PATH, ConfigManager  # noqa: E402


def main():
    db_manager = DatabaseManager(DEFAULT_DB_PATH)
    try:
        config_manager = ConfigManager()
        lobby = Lobby(db_manager, config_manager, PlayerManager(db_manager), AnalyticsCenter(db_manager))
        lobby.run()
    finally:
        db_manager.close()


if __name__ == "__main__":
    main()
