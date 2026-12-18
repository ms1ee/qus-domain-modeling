"""Program entry point for the command-line board game battle and statistics system."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data.database import DatabaseManager  # noqa: E402
from lobby import Lobby  # noqa: E402
from utils.config import ConfigManager  # noqa: E402


def main():
    config = ConfigManager()
    db = DatabaseManager(config.db_path)
    try:
        Lobby(db, config).run()
    except KeyboardInterrupt:
        print("\n检测到中断，系统已安全退出。")
    finally:
        db.close()
        config.save()


if __name__ == "__main__":
    main()
