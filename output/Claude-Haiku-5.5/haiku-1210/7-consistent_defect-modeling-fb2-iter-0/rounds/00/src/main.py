"""Entry point: python src/main.py"""

import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from data.database import DatabaseManager  # noqa: E402
from lobby import GameLobby  # noqa: E402
from utils.config import ConfigManager  # noqa: E402

PROJECT_ROOT = os.path.dirname(BASE_DIR)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DB_FILE = os.path.join(DATA_DIR, "battle.db")
CONFIG_FILE = os.path.join(DATA_DIR, "system_config.json")


def main():
    db_manager = DatabaseManager(DB_FILE)
    config_manager = ConfigManager(CONFIG_FILE)
    try:
        lobby = GameLobby(db_manager, config_manager)
        lobby.run()
    except KeyboardInterrupt:
        print("\n程序已中断。")
    finally:
        db_manager.close()


if __name__ == "__main__":
    main()
