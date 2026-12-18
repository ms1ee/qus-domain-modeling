"""Entry point for the command line board game battle and statistics system."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from app.lobby import Lobby  # noqa: E402
from data.database import DatabaseManager  # noqa: E402
from utils.config import DEFAULT_DB_PATH, ConfigManager  # noqa: E402


def main():
    config_manager = ConfigManager()
    config_manager.load()
    db_manager = DatabaseManager(DEFAULT_DB_PATH)
    try:
        Lobby(db_manager, config_manager).run()
    except (KeyboardInterrupt, EOFError):
        print("\n系统已退出。")
    finally:
        try:
            config_manager.save()
        finally:
            db_manager.close()


if __name__ == "__main__":
    main()
