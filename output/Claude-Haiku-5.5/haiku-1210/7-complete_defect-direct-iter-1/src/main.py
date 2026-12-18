"""Entry point of the command line board game battle and statistics system."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data.database import DatabaseManager  # noqa: E402
from ui.app import GameApp  # noqa: E402
from utils.config import ConfigManager, PROJECT_ROOT  # noqa: E402

DB_PATH = os.path.join(PROJECT_ROOT, "data", "battle.db")


def main():
    config = ConfigManager()
    db = DatabaseManager(DB_PATH)
    try:
        app = GameApp(db, config)
        app.run()
    finally:
        db.close()


if __name__ == "__main__":
    main()
