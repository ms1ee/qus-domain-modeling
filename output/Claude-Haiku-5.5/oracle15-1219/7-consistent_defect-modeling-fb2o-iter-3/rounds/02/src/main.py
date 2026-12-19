"""Application entry point: run with `python src/main.py`."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data.database import DatabaseManager  # noqa: E402
from lobby import Lobby  # noqa: E402
from utils.config import ConfigManager  # noqa: E402


def main():
    project_root = os.path.dirname(SRC_DIR)
    db_path = os.path.join(project_root, "data", "battles.db")
    db = DatabaseManager(db_path)
    try:
        Lobby(db, ConfigManager()).run()
    finally:
        db.close()


if __name__ == "__main__":
    main()
