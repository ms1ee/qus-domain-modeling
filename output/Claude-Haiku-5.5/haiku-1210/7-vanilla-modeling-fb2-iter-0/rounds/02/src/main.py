"""Entry point of the command line board game battle system."""
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from data.database import DatabaseManager  # noqa: E402
from ui.lobby import GameLobby  # noqa: E402
from utils.config import ConfigManager  # noqa: E402


def main():
    config = ConfigManager()
    db = DatabaseManager(config.get_db_path())
    try:
        lobby = GameLobby(db, config)
        lobby.run()
    except KeyboardInterrupt:
        print("\n系统已中断退出。")
    finally:
        config.save()
        db.close()


if __name__ == "__main__":
    main()
