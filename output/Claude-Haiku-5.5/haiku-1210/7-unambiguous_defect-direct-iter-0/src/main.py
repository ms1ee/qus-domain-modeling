"""Entry point for the command line board game battle and statistics system."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data.database import DatabaseManager  # noqa: E402
from ui.menus import MainMenu  # noqa: E402
from utils.config import ConfigManager  # noqa: E402


def main():
    data_dir = os.path.join(PROJECT_ROOT, "data")
    config = ConfigManager(os.path.join(data_dir, "config.json"))
    db_path = config.get("db_path")
    if not os.path.isabs(db_path):
        db_path = os.path.join(PROJECT_ROOT, db_path)
    db = DatabaseManager(db_path)
    try:
        MainMenu(db, config, export_dir=data_dir).run()
    finally:
        db.close()


if __name__ == "__main__":
    main()
