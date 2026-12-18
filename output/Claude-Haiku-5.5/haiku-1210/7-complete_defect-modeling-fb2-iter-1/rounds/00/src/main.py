"""Application entry point. Run with: python src/main.py"""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data.database import DatabaseManager  # noqa: E402
from ui.lobby import Lobby  # noqa: E402
from utils.config import ConfigManager, DEFAULT_DB_PATH  # noqa: E402


def main():
    config = ConfigManager()
    db = DatabaseManager(DEFAULT_DB_PATH)
    try:
        Lobby(db, config).run()
    except (KeyboardInterrupt, EOFError):
        print("\n检测到异常退出，已保存当前状态。")
    finally:
        config.record_exit()
        db.close()


if __name__ == "__main__":
    main()
