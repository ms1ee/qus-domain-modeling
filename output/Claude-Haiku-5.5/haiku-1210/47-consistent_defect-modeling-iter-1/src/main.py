"""Entry point for the Library Management System.

Run with:  python main.py   (from the src directory)
       or: python src/main.py   (from the project root)
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import ensure_directories  # noqa: E402
from services.auth_service import auth_service  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from ui.console import ExitRequested  # noqa: E402
from ui.menus import main_menu  # noqa: E402
from utils.database import init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main():
    ensure_directories()
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    init_database()
    backup_service.start_periodic_backup()
    log_system_event("STARTUP", "Library Management System started")
    try:
        main_menu()
    except (ExitRequested, KeyboardInterrupt):
        print()
    finally:
        auth_service.logout()
        log_system_event("SHUTDOWN", "Library Management System stopped")
        print("Thank you for using the Library Management System. Goodbye!")


if __name__ == "__main__":
    main()
