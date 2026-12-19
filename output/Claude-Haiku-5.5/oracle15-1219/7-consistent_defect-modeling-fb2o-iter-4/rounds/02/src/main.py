"""Entry point of the Command Line Board Game Battle and Data Statistics System."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from app.lobby import Lobby  # noqa: E402
from data.database import DatabaseManager  # noqa: E402
from utils.config import DEFAULT_CONFIG_DIR, ConfigManager  # noqa: E402

DB_PATH = os.path.join(DEFAULT_CONFIG_DIR, "battles.db")


def main():
    config = ConfigManager()
    db = DatabaseManager(DB_PATH)
    try:
        Lobby(db, config).run()
    except (KeyboardInterrupt, EOFError):
        print("\n系统已退出。")
    finally:
        db.close()


if __name__ == "__main__":
    main()
