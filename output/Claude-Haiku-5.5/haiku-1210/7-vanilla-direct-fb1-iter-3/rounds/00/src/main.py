"""Program entry point for the board game battle and statistics system."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from data.database import DatabaseManager  # noqa: E402
from ui.menu import LobbyMenu  # noqa: E402
from utils.config import ConfigManager  # noqa: E402


def main():
    project_root = os.path.dirname(_SRC_DIR)
    data_dir = os.path.join(project_root, "data")
    os.makedirs(data_dir, exist_ok=True)
    config_path = os.path.join(data_dir, "config.json")
    export_path = os.path.join(data_dir, "analysis_export.csv")

    config = ConfigManager()
    config.load(config_path)
    db = DatabaseManager(os.path.join(data_dir, "game.db"))
    try:
        LobbyMenu(db, config, config_path, export_path).run()
    except (KeyboardInterrupt, EOFError):
        print("\n检测到异常退出，未完成的对局已保存，可在下次启动时继续。")
    finally:
        config.save(config_path)
        db.close()


if __name__ == "__main__":
    main()
