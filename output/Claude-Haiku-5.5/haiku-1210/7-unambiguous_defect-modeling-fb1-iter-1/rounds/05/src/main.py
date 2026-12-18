"""Entry point for the command line board game system."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from app.lobby import GameLobby  # noqa: E402
from data.database import DatabaseManager  # noqa: E402
from game.player import PlayerManager  # noqa: E402
from utils.config import DEFAULT_CONFIG_FILENAME, ConfigManager  # noqa: E402

DEFAULT_DB_PATH = "boardgame.db"


def main():
    db_path = os.environ.get("BOARD_GAME_DB", DEFAULT_DB_PATH)
    config_path = os.path.join(os.getcwd(), DEFAULT_CONFIG_FILENAME)
    config = ConfigManager(config_path)
    db = DatabaseManager(db_path)
    try:
        player_manager = PlayerManager(db, config.get_max_player_profiles())
        lobby = GameLobby(db, config, player_manager)
        lobby.run()
    except KeyboardInterrupt:
        print("\n检测到中断，已保存的对局数据可通过【继续对局】恢复。")
    finally:
        db.close()


if __name__ == "__main__":
    main()
