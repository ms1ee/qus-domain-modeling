"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from ui.main_menu import MainMenu, print_database_report  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def main():
    print("=" * 64)
    print(" Library Management System")
    print("=" * 64)
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    init_database()
    print_database_report()
    backup_service.start_periodic_backup()
    log_system_event("SYSTEM_START", "Library Management System started")
    try:
        MainMenu().run()
    except Exception as exc:  # last-resort protection so the program exits cleanly
        log_error("main", repr(exc))
        print("An unexpected error occurred. Details were written to logs/system.log.")
    finally:
        backup_service.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("SYSTEM_STOP", "Library Management System stopped")
    print("Thank you for using the Library Management System. Goodbye!")


if __name__ == "__main__":
    main()
