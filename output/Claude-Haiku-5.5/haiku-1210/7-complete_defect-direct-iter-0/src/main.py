"""Application entry point for the command line board game system."""

import os
import sys

# Allow running as "python src/main.py" from any working directory.
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from data.analytics import AnalyticsCenter  # noqa: E402
from data.database import DatabaseManager  # noqa: E402
from game.player import PlayerManager  # noqa: E402
from ui.lobby import Lobby  # noqa: E402
from utils.config import DEFAULT_DB_PATH, ConfigManager  # noqa: E402


def main():
    config = ConfigManager()
    db = DatabaseManager(DEFAULT_DB_PATH)
    try:
        lobby = Lobby(db, config, PlayerManager(db), AnalyticsCenter(db))
        lobby.run()
    finally:
        config.save()
        db.close()


if __name__ == "__main__":
    main()
