"""Entry point for the command line board game battle and statistics system."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data.analytics import AnalyticsCenter  # noqa: E402
from data.database import DatabaseManager  # noqa: E402
from game.lobby import GameLobby  # noqa: E402
from game.player import PlayerManager  # noqa: E402
from utils.config import ConfigManager  # noqa: E402


def main():
    config = ConfigManager()
    db = DatabaseManager(config.database_path)
    player_manager = PlayerManager(db, config.max_player_profiles)
    analytics = AnalyticsCenter(db)
    lobby = GameLobby(db, config, player_manager, analytics)
    lobby.run()


if __name__ == "__main__":
    main()
