"""Application entry point for the Command Line Board Game Battle and Data Statistics System."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data.database import DatabaseManager  # noqa: E402
from lobby import Lobby  # noqa: E402
from utils.config import ConfigManager  # noqa: E402

DEFAULT_DB_PATH = os.path.join(os.path.dirname(SRC_DIR), "data", "board_game.db")


def main():
    db_path = os.environ.get("BOARD_GAME_DB", DEFAULT_DB_PATH)
    db = DatabaseManager(db_path)
    config = ConfigManager()
    saved_config = db.get_state("config")
    if saved_config:
        config.from_json(saved_config)
    try:
        Lobby(db, config).run()
    except KeyboardInterrupt:
        print("\n检测到中断，系统已退出。未完成对局已保存。")
    finally:
        db.close()


if __name__ == "__main__":
    main()
