import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.menu import MainMenu  # noqa: E402
from app.ui import Console  # noqa: E402
from data.database import DatabaseManager  # noqa: E402
from utils.config import ConfigManager, DEFAULT_DB_PATH  # noqa: E402


def main():
    config = ConfigManager()
    config.load()
    db = DatabaseManager(DEFAULT_DB_PATH)
    console = Console()
    try:
        MainMenu(db, config, console).run()
    except (EOFError, KeyboardInterrupt):
        console.print("\n程序已退出，未完成的对局已保存。")
    finally:
        config.save()
        db.close()


if __name__ == "__main__":
    main()
