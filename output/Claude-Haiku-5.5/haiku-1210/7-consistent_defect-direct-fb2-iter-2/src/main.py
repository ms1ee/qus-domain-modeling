"""Entry point of the Command Line Board Game Battle and Data Statistics System."""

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
    db = DatabaseManager(config.get_db_path())
    try:
        Lobby(db, config).run()
    except (EOFError, KeyboardInterrupt):
        print("\n系统已退出。")
    finally:
        config.save()
        db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
