"""Entry point for the command line board game battle and data statistics system."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data.database import DatabaseManager  # noqa: E402
from ui.menu import MainMenu  # noqa: E402
from utils.config import ConfigManager  # noqa: E402


def main():
    config = ConfigManager()
    db = DatabaseManager(config.get("database_path", "board_games.db"))
    recovered = not config.get("last_exit_clean", True)
    config.set("last_exit_clean", False)
    try:
        if recovered:
            print("检测到上次异常退出，未完成的对局已保留，可通过“继续对局”恢复。")
        menu = MainMenu(db, config)
        menu.run()
        config.set("last_exit_clean", True)
    except (KeyboardInterrupt, EOFError):
        print("\n系统已退出。")
        config.set("last_exit_clean", True)
    finally:
        db.close()


if __name__ == "__main__":
    main()
