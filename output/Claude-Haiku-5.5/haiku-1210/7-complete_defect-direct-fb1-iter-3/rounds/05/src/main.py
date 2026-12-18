"""Entry point: python src/main.py"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data.database import DatabaseManager  # noqa: E402
from ui.menu import MainMenu  # noqa: E402
from utils.config import ConfigManager  # noqa: E402


def main():
    data_dir = os.path.join(PROJECT_ROOT, "data")
    db = DatabaseManager(os.path.join(data_dir, "battle_records.db"))
    config = ConfigManager(os.path.join(data_dir, "config.json"))
    try:
        menu = MainMenu(db, config, export_dir=data_dir)
        menu.run()
    finally:
        db.close()


if __name__ == "__main__":
    main()
