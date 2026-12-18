"""Entry point: python src/main.py"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from app.menu import MainMenu  # noqa: E402
from data.database import DatabaseManager  # noqa: E402
from utils.config import ConfigManager, PROJECT_ROOT  # noqa: E402

DEFAULT_DB_PATH = os.path.join(PROJECT_ROOT, "data", "board_game.db")


def main():
    db_path = os.environ.get("BOARD_GAME_DB", DEFAULT_DB_PATH)
    db = DatabaseManager(db_path)
    config = ConfigManager()
    try:
        MainMenu(db, config).run()
    except KeyboardInterrupt:
        print("\n检测到中断，已保存当前进度并退出。")
    finally:
        db.close()


if __name__ == "__main__":
    main()
