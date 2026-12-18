"""Application entry point. Run with: python src/main.py (from the project root)."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import APP_NAME  # noqa: E402
from ui.console import print_info, print_title  # noqa: E402
from ui.menus import build_main_menu  # noqa: E402
from utils.backup import backup_manager  # noqa: E402
from utils.database import print_database_status  # noqa: E402


def main():
    print_title(APP_NAME)
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    print_database_status()
    backup_manager.start_periodic_backup()
    build_main_menu().run()
    print_info("Thank you for using the Library Management System. Goodbye!")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nProgram interrupted. Goodbye!")
