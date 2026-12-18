"""Program entry point: python src/main.py"""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data.analytics import AnalyticsCenter  # noqa: E402
from data.database import DatabaseManager  # noqa: E402
from game.player import PlayerManager  # noqa: E402
from ui.menu import MainMenu  # noqa: E402
from utils.config import PROJECT_ROOT, ConfigManager  # noqa: E402

DB_PATH = os.path.join(PROJECT_ROOT, "data", "boardgame.db")


def main():
    config = ConfigManager()
    db = DatabaseManager(DB_PATH)
    try:
        player_manager = PlayerManager(db, max_profiles=config.max_player_profiles)
        analytics = AnalyticsCenter(db)
        menu = MainMenu(db, config, player_manager, analytics)
        menu.run()
    except (EOFError, KeyboardInterrupt):
        print("\n程序已中断，未完成的对局已保存。")
        try:
            db.record_exit(__import__("time").time())
        except Exception:
            pass
    finally:
        db.close()


if __name__ == "__main__":
    main()
