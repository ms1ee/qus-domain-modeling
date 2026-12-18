"""Application entry point for the board game battle and statistics system."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SRC_DIR)
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from app.lobby import Lobby  # noqa: E402
from data.database import DatabaseManager  # noqa: E402
from utils.config import ConfigManager  # noqa: E402


def main():
    db_path = os.path.join(ROOT_DIR, "data", "battle.db")
    config = ConfigManager()
    db = DatabaseManager(db_path)
    try:
        Lobby(db, config).run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")
    finally:
        db.close()


if __name__ == "__main__":
    main()
