"""Entry point for the command line board game battle and statistics system."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data.analytics import AnalyticsCenter  # noqa: E402
from data.database import DatabaseManager  # noqa: E402
from game.player import PlayerManager  # noqa: E402
from ui.lobby import Lobby  # noqa: E402
from utils.config import DATA_DIR, ConfigManager  # noqa: E402


def main():
    db_path = os.path.join(DATA_DIR, "battles.db")
    db_manager = DatabaseManager(db_path)
    try:
        config_manager = ConfigManager()
        player_manager = PlayerManager(db_manager, config_manager)
        analytics = AnalyticsCenter(db_manager)
        lobby = Lobby(db_manager, config_manager, player_manager, analytics)
        lobby.run()
    except KeyboardInterrupt:
        print("\n系统已退出。")
    finally:
        db_manager.close()


if __name__ == "__main__":
    main()
