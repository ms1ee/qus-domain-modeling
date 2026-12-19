"""Entry point for the Command Line Board Game Battle and Data Statistics System."""

import logging
import os
import sys

from utils.config import ConfigManager, DATA_DIR
from data.database import DatabaseManager
from data.analytics import AnalyticsCenter
from game.player import PlayerManager
from ui.lobby import Lobby


def setup_logging():
    """Write operation logs (moves, undo, forfeit) to data/logs/operations.log."""
    log_dir = os.path.join(DATA_DIR, "logs")
    os.makedirs(log_dir, exist_ok=True)
    logging.basicConfig(
        filename=os.path.join(log_dir, "operations.log"),
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        encoding="utf-8",
    )


def main():
    setup_logging()
    config = ConfigManager()
    db = DatabaseManager(config.get_db_path())
    try:
        player_manager = PlayerManager(db, max_players=config.get_max_players())
        analytics = AnalyticsCenter(db)
        lobby = Lobby(db, config, player_manager, analytics)
        lobby.run()
    except (KeyboardInterrupt, EOFError):
        print("\n系统已退出，未完成的对局已保存。")
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
