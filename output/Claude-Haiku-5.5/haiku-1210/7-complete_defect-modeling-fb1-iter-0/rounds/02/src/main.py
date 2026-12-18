"""Entry point of the command line board game battle and data statistics system."""
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from data.analytics import AnalyticsCenter  # noqa: E402
from data.database import DatabaseManager  # noqa: E402
from game.player import PlayerManager  # noqa: E402
from lobby import Lobby  # noqa: E402
from utils.config import ConfigManager, DB_FILE  # noqa: E402


def main():
    db = DatabaseManager(DB_FILE)
    try:
        config = ConfigManager()
        players = PlayerManager(db)
        analytics = AnalyticsCenter(db)
        Lobby(db, config, players, analytics).run()
    finally:
        db.close()


if __name__ == "__main__":
    main()
