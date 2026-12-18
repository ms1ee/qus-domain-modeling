"""Program entry point: python src/main.py"""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data.database import DatabaseManager  # noqa: E402
from lobby import Lobby  # noqa: E402
from utils.config import ConfigManager, PROJECT_ROOT  # noqa: E402


def main():
    data_dir = os.path.join(PROJECT_ROOT, "data")
    os.makedirs(data_dir, exist_ok=True)
    db = DatabaseManager(os.path.join(data_dir, "battle_records.db"))
    config = ConfigManager()
    try:
        Lobby(db, config).run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")
    finally:
        db.close()


if __name__ == "__main__":
    main()
