"""Entry point for the Command Line Board Game Battle and Data Statistics System."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data.database import DatabaseManager, DEFAULT_DB_PATH  # noqa: E402
from ui.lobby import GameLobby  # noqa: E402
from utils.config import ConfigManager  # noqa: E402


def main():
    db = DatabaseManager(DEFAULT_DB_PATH)
    config = ConfigManager()
    try:
        GameLobby(db, config).run()
    except (KeyboardInterrupt, EOFError):
        print("\n系统已退出。")
    finally:
        db.close()


if __name__ == "__main__":
    main()
