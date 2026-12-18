"""Program entry point: python src/main.py"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data.database import DatabaseManager  # noqa: E402
from ui.app import App  # noqa: E402
from utils.config import ConfigManager, PROJECT_ROOT  # noqa: E402


def main():
    db_path = os.path.join(PROJECT_ROOT, "data", "battle.db")
    db = DatabaseManager(db_path)
    config = ConfigManager()
    try:
        App(db, config).run()
    finally:
        db.close()


if __name__ == "__main__":
    main()
