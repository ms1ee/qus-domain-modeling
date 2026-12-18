"""Entry point for the command line board game battle and data statistics system."""
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from data.database import DEFAULT_DB_PATH, DatabaseManager  # noqa: E402
from game.lobby import GameLobby  # noqa: E402
from utils.config import DEFAULT_CONFIG_PATH, ConfigManager  # noqa: E402


def main():
    db = DatabaseManager(DEFAULT_DB_PATH)
    try:
        config = ConfigManager(DEFAULT_CONFIG_PATH)
        GameLobby(db, config).run()
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
