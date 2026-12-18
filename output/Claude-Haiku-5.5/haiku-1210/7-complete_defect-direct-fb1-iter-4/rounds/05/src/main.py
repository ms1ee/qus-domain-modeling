"""Entry point of the Command Line Board Game Battle and Data Statistics System."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data.database import DatabaseManager  # noqa: E402
from ui.lobby import Lobby  # noqa: E402
from utils.config import ConfigManager  # noqa: E402

DATA_DIR_NAME = "data"
DB_FILE_NAME = "board_game.db"


def main():
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    data_dir = os.path.join(project_root, DATA_DIR_NAME)
    os.makedirs(data_dir, exist_ok=True)
    db = DatabaseManager(os.path.join(data_dir, DB_FILE_NAME))
    config = ConfigManager()
    try:
        Lobby(db, config).run()
    except KeyboardInterrupt:
        print("\n系统已退出。")
    finally:
        db.close()


if __name__ == "__main__":
    main()
