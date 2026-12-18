"""Entry point for the command line board game battle and data statistics system."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data.database import DatabaseManager  # noqa: E402
from game.lobby import GameLobby  # noqa: E402
from utils.config import ConfigManager  # noqa: E402


def main():
    config = ConfigManager()
    db = DatabaseManager(config.database_path)
    try:
        lobby = GameLobby(db, config)
        lobby.run()
    except KeyboardInterrupt:
        print("\n程序已中断，未完成的数据已保存。")
    finally:
        db.close()


if __name__ == "__main__":
    main()
