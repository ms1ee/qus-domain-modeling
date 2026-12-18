"""Entry point for the Command Line Board Game Battle and Data Statistics System."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data.database import DatabaseManager  # noqa: E402
from utils.config import ConfigManager  # noqa: E402
from ui.lobby import Lobby  # noqa: E402


def main():
    base_dir = os.getcwd()
    db_path = os.environ.get("BOARD_GAME_DB", os.path.join(base_dir, "board_game.db"))
    config_path = os.path.join(os.path.dirname(os.path.abspath(db_path)), "board_game_config.json")
    db = DatabaseManager(db_path)
    config = ConfigManager(config_path)
    try:
        Lobby(db, config).run()
    except KeyboardInterrupt:
        print("\n系统已退出。")
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
