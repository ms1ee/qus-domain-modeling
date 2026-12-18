"""Application entry point."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data.database import DatabaseManager  # noqa: E402
from ui.lobby import GameLobby  # noqa: E402
from utils.config import ConfigManager  # noqa: E402

DATABASE_PATH = "board_game.db"


def main():
    db = DatabaseManager(DATABASE_PATH)
    config = ConfigManager()
    try:
        GameLobby(db, config).run()
    finally:
        db.close()


if __name__ == "__main__":
    main()
