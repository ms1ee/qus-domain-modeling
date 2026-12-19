"""Entry point for the command line board game battle and statistics system."""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data.database import DatabaseManager  # noqa: E402
from ui.lobby import Lobby  # noqa: E402
from utils.config import ConfigManager  # noqa: E402


def main():
    config = ConfigManager()
    db = DatabaseManager(config.get_db_path())
    try:
        Lobby(db, config).run()
    except KeyboardInterrupt:
        print("\nSystem interrupted. Unfinished battles have been saved.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
