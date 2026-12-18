"""Entry point for the command-line board game battle and statistics system."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data.database import DatabaseManager  # noqa: E402
from ui.lobby import GameLobby  # noqa: E402
from utils.config import DEFAULT_DB_PATH, ConfigManager  # noqa: E402


def main():
    config = ConfigManager()
    db = DatabaseManager(config.get("database_path") or DEFAULT_DB_PATH)
    lobby = GameLobby(db, config)
    try:
        lobby.run()
    except (EOFError, KeyboardInterrupt):
        print("\n检测到中断，正在保存状态...")
        lobby.exit_system()
    finally:
        db.close()


if __name__ == "__main__":
    main()
