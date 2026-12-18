"""Application entry point. Run with: python src/main.py"""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from data.database import DatabaseManager  # noqa: E402
from ui.menu import Lobby  # noqa: E402
from utils.config import DEFAULT_DB_PATH, ConfigManager  # noqa: E402


def main():
    config = ConfigManager()
    db = DatabaseManager(DEFAULT_DB_PATH)
    try:
        Lobby(db, config).run()
    except (KeyboardInterrupt, EOFError):
        print("\n检测到中断，正在保存数据并退出。")
        config.save()
    finally:
        db.close()


if __name__ == "__main__":
    main()
