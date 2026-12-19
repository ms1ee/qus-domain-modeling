"""Entry point of the command line board game battle and data statistics system."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data.database import DatabaseManager  # noqa: E402
from ui.lobby import GameLobby  # noqa: E402
from utils.config import ConfigManager  # noqa: E402


def main():
    db_path = os.path.join(PROJECT_ROOT, "data", "battle_records.db")
    config_path = os.path.join(PROJECT_ROOT, "data", "system_config.json")
    db_manager = DatabaseManager(db_path)
    config_manager = ConfigManager(config_path)
    lobby = GameLobby(db_manager, config_manager)
    try:
        lobby.run()
    except KeyboardInterrupt:
        print("\n系统已中断退出。")
    finally:
        db_manager.close()


if __name__ == "__main__":
    main()
