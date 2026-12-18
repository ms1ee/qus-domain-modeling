"""Application entry point for the command line board game system."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data.database import DatabaseManager  # noqa: E402
from ui.menu import MainMenu  # noqa: E402
from utils.config import ConfigManager  # noqa: E402


def main():
    config = ConfigManager()
    db_manager = DatabaseManager(config.get_db_path())
    MainMenu(db_manager, config).run()


if __name__ == "__main__":
    main()
