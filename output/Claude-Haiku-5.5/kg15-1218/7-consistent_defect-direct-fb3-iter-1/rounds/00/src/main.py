"""Entry point: python src/main.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data.database import DatabaseManager  # noqa: E402
from ui.menu import MainMenu  # noqa: E402
from utils.config import DATA_DIR, ConfigManager  # noqa: E402

DB_PATH = os.path.join(DATA_DIR, "battle_records.db")


def main():
    config = ConfigManager()
    config.load()
    db = DatabaseManager(DB_PATH)
    try:
        MainMenu(db, config).run()
    except (KeyboardInterrupt, EOFError):
        print("\n系统异常退出，未完成对局已保存，下次可通过'继续对战'恢复。")
    finally:
        db.close()


if __name__ == "__main__":
    main()
