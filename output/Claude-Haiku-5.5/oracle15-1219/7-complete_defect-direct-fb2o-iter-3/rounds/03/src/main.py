"""Entry point of the Command Line Board Game Battle and Data Statistics System."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data.analytics import AnalyticsCenter  # noqa: E402
from data.database import DatabaseManager  # noqa: E402
from game.player import PlayerManager  # noqa: E402
from ui.lobby import Lobby  # noqa: E402
from utils.config import ConfigManager, default_config_path  # noqa: E402


def default_db_path():
    project_root = os.path.dirname(SRC_DIR)
    return os.path.join(project_root, "data", "battles.db")


def main():
    db_manager = DatabaseManager(default_db_path())
    config_manager = ConfigManager(default_config_path())
    player_manager = PlayerManager(db_manager)
    analytics = AnalyticsCenter(db_manager)
    lobby = Lobby(db_manager, config_manager, player_manager, analytics)
    try:
        lobby.run()
    except (EOFError, KeyboardInterrupt):
        print("\n检测到退出信号，系统已关闭。")
    finally:
        db_manager.close()


if __name__ == "__main__":
    main()
