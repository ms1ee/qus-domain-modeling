"""Program entry point: prepares paths, opens storage and starts the lobby."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data.database import DatabaseManager  # noqa: E402
from ui.lobby import Lobby  # noqa: E402
from utils.config import ConfigManager  # noqa: E402


def main():
    data_dir = os.path.normpath(os.path.join(SRC_DIR, "..", "data"))
    config = ConfigManager(os.path.join(data_dir, "config.json"))
    db = DatabaseManager(os.path.join(data_dir, "boardgame.db"))
    try:
        Lobby(db, config).run()
    finally:
        db.close()


if __name__ == "__main__":
    main()
