"""Entry point of the Command Line Board Game Battle and Data Statistics System."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

PROJECT_ROOT = os.path.dirname(SRC_DIR)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
EXPORT_DIR = os.path.join(PROJECT_ROOT, "exports")

from app.lobby import Lobby  # noqa: E402
from data.analytics import AnalyticsCenter  # noqa: E402
from data.database import DatabaseManager  # noqa: E402
from game.player import PlayerManager  # noqa: E402
from utils.config import ConfigManager  # noqa: E402


def main():
    os.makedirs(DATA_DIR, exist_ok=True)
    config = ConfigManager(os.path.join(DATA_DIR, "config.json"))
    db = DatabaseManager(os.path.join(DATA_DIR, "battles.db"))
    try:
        player_manager = PlayerManager(db, config)
        analytics = AnalyticsCenter(db)
        lobby = Lobby(db, config, player_manager, analytics, export_dir=EXPORT_DIR)
        lobby.run()
    finally:
        db.close()


if __name__ == "__main__":
    main()
