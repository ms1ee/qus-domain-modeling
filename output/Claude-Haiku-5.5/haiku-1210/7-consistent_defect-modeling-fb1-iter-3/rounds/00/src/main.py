"""Entry point for the command line board game battle and statistics system."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from app.lobby import GameLobby  # noqa: E402
from data.database import DatabaseManager  # noqa: E402
from utils.config import ConfigManager  # noqa: E402


def main():
    project_root = os.path.dirname(SRC_DIR)
    config = ConfigManager()
    db = DatabaseManager(os.path.join(project_root, "boardgame.db"))
    lobby = GameLobby(db, config)
    try:
        lobby.run()
    finally:
        db.close()


if __name__ == "__main__":
    main()
