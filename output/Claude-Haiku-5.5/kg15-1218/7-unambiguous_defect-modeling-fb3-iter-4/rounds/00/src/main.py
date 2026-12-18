"""Entry point of the command-line board game battle and data statistics system."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from app.lobby import Lobby  # noqa: E402
from data.analytics import AnalyticsCenter  # noqa: E402
from data.database import DatabaseManager  # noqa: E402
from game.player import PlayerManager  # noqa: E402
from utils.config import ConfigManager  # noqa: E402


def main():
    project_root = os.path.dirname(SRC_DIR)
    db_path = os.path.join(project_root, "data", "battle.db")
    export_dir = os.path.join(project_root, "exports")

    db = DatabaseManager(db_path)
    try:
        config = ConfigManager()
        player_manager = PlayerManager(db)
        analytics = AnalyticsCenter(db)
        lobby = Lobby(db, player_manager, config, analytics, export_dir)
        lobby.run()
    finally:
        db.close()


if __name__ == "__main__":
    main()
