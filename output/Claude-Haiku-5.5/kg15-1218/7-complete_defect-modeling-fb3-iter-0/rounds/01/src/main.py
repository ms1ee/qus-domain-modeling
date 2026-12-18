"""Application entry point: python src/main.py"""

import os
import sys
import time

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from app.lobby import Lobby  # noqa: E402
from data.database import DatabaseManager  # noqa: E402
from utils.config import ConfigManager  # noqa: E402


def main():
    config = ConfigManager()
    db = DatabaseManager(config.db_path)
    lobby = Lobby(db, config)
    try:
        lobby.run()
    except (KeyboardInterrupt, EOFError):
        print("\n系统已中断退出，未完成的对局已保存。")
    finally:
        config.set_last_exit_time(time.time())
        config.save()
        db.close()


if __name__ == "__main__":
    main()
