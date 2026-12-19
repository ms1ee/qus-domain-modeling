"""Entry point of the command line board game battle and statistics system."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data.analytics import AnalyticsCenter  # noqa: E402
from data.database import DatabaseManager  # noqa: E402
from game.player import PlayerManager  # noqa: E402
from ui.menu import MainMenu  # noqa: E402
from utils.config import ConfigManager  # noqa: E402


def main():
    config = ConfigManager()
    db = DatabaseManager(config.get_db_path(), config.get_cache_interval())
    try:
        menu = MainMenu(
            db,
            config,
            PlayerManager(db, config.get_max_players()),
            AnalyticsCenter(db),
        )
        menu.run()
    except (KeyboardInterrupt, EOFError):
        print("\n系统已退出。")
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
