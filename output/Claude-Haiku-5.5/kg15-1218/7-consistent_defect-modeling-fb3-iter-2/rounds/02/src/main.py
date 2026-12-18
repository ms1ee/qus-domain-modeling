"""Entry point for the command line board game battle and data statistics system."""
import os
import sys
import time

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data.analytics import AnalyticsCenter  # noqa: E402
from data.database import DatabaseManager  # noqa: E402
from game.player import PlayerManager  # noqa: E402
from ui.lobby import GameLobby  # noqa: E402
from utils.config import ConfigManager  # noqa: E402


def main():
    config = ConfigManager()
    db = DatabaseManager(config.db_path)
    try:
        lobby = GameLobby(db, config, PlayerManager(db), AnalyticsCenter(db))
        lobby.run()
    except KeyboardInterrupt:
        print("\n检测到中断，正在保存系统状态...")
        config.set_last_exit_time(time.time())
        config.save()
    finally:
        db.close()


if __name__ == "__main__":
    main()
