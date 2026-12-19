"""Entry point for the command-line board game battle and statistics system."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data.database import DatabaseManager  # noqa: E402
from lobby import GameLobby  # noqa: E402
from utils.config import DEFAULT_DB_PATH, ConfigManager  # noqa: E402


def main():
    config = ConfigManager()
    db = DatabaseManager(DEFAULT_DB_PATH)
    try:
        GameLobby(db, config).run()
    except KeyboardInterrupt:
        print("\n检测到中断，未完成的对局已缓存，可在下次启动时恢复。")
    finally:
        db.close()


if __name__ == "__main__":
    main()
