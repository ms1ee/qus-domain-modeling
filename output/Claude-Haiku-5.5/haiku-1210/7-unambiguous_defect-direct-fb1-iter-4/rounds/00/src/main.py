"""Entry point of the command line board game battle and statistics system."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data.database import DatabaseManager  # noqa: E402
from ui.lobby import Lobby  # noqa: E402
from utils.config import ConfigManager  # noqa: E402


def main():
    config = ConfigManager()
    db = DatabaseManager(config.db_path)
    try:
        Lobby(db, config).run()
    except KeyboardInterrupt:
        print("\n程序已中断，未完成的对局已尽量保存。")
    finally:
        try:
            config.save()
        finally:
            db.close()


if __name__ == "__main__":
    main()
