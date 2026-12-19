"""Entry point for the command line board game battle and data statistics system."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.lobby import GameLobby  # noqa: E402
from data.database import DatabaseManager  # noqa: E402
from utils.config import ConfigManager  # noqa: E402


def main():
    config = ConfigManager()
    db = DatabaseManager(config.database_path)
    lobby = GameLobby(db, config)
    try:
        lobby.run()
    except (EOFError, KeyboardInterrupt):
        print("\n检测到中断，系统已保存当前进度并退出。")
    finally:
        db.close()


if __name__ == "__main__":
    main()
