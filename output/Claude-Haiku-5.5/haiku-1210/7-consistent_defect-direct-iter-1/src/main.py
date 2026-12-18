"""Entry point of the command-line board game battle and data statistics system."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from app.lobby import GameLobby  # noqa: E402
from data.database import DatabaseManager  # noqa: E402
from utils.config import ConfigManager  # noqa: E402

DB_PATH = os.path.join(PROJECT_ROOT, "data", "board_game.db")


def main():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    db_manager = DatabaseManager(DB_PATH)
    config_manager = ConfigManager()
    try:
        GameLobby(db_manager, config_manager).run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")
    finally:
        db_manager.close()


if __name__ == "__main__":
    main()
