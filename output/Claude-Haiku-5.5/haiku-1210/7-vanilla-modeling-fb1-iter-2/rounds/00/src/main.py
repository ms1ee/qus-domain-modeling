"""Entry point for the command line board game battle and data statistics system."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.lobby import GameLobby  # noqa: E402
from data.database import DatabaseManager  # noqa: E402
from utils.config import ConfigManager  # noqa: E402


def main():
    config_manager = ConfigManager()
    db_manager = DatabaseManager(config_manager.database_path)
    try:
        lobby = GameLobby(db_manager, config_manager)
        lobby.run()
    finally:
        db_manager.close()


if __name__ == "__main__":
    main()
