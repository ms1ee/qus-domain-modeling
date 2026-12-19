"""Entry point for the command-line board game battle and statistics system."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from app.lobby import Lobby  # noqa: E402
from data.database import DatabaseManager  # noqa: E402
from utils.config import DB_PATH, ConfigManager  # noqa: E402


def main():
    db = DatabaseManager(DB_PATH)
    try:
        config = ConfigManager()
        lobby = Lobby(db, config_manager=config)
        lobby.run()
    except (KeyboardInterrupt, SystemExit):
        print("\n系统已退出。")
    finally:
        db.close()


if __name__ == "__main__":
    main()
