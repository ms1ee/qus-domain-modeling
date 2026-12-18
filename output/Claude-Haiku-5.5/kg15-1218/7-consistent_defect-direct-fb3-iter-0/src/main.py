"""Program entry point."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data.database import DatabaseManager  # noqa: E402
from ui.menu import MainMenu  # noqa: E402
from utils.config import ConfigManager  # noqa: E402


def main():
    config = ConfigManager()
    db = DatabaseManager(config.db_path)
    try:
        MainMenu(db, config).run()
    except (EOFError, KeyboardInterrupt):
        print("\n检测到中断，系统已安全退出。")
    finally:
        config.save()
        db.close()


if __name__ == "__main__":
    main()
