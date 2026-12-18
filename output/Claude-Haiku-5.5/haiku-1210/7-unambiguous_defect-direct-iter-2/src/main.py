"""Application entry point for the board game battle and statistics system."""
from __future__ import annotations

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from data.analytics import AnalyticsCenter  # noqa: E402
from data.database import DatabaseManager  # noqa: E402
from game.player import PlayerManager  # noqa: E402
from ui.menu import MainMenu  # noqa: E402
from utils.config import ConfigManager  # noqa: E402


def main() -> int:
    config = ConfigManager()
    db = DatabaseManager(config.get_db_path())
    try:
        menu = MainMenu(db, config, PlayerManager(db), AnalyticsCenter(db))
        menu.run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。未完成的对局已自动保存，可通过“继续对局”恢复。")
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
