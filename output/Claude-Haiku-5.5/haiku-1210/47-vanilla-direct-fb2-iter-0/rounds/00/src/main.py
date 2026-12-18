"""Entry point of the Library Management System.

Run with:  python main.py   (from the src directory, or: python src/main.py)
"""
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from cli.console import print_error, print_info, print_success, print_title  # noqa: E402
from cli.main_menu import MainMenu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import BACKUP_INTERVAL_HOURS  # noqa: E402
from services.auth_service import auth_service  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main():
    print_title("LIBRARY MANAGEMENT SYSTEM")
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    print_info(f"Database mode: {db_mode_manager.mode} ({db_manager.db_path})")

    if init_database(verbose=True):
        print_success("Database is ready.")
    else:
        print_error("Database is not available. Database functions will fail until the issue is fixed.")

    backup_path = backup_service.backup_database()
    if backup_path:
        print_info(f"Startup backup saved to: {backup_path}")
    backup_service.start_periodic_backup(BACKUP_INTERVAL_HOURS)

    try:
        MainMenu().run()
    except (KeyboardInterrupt, EOFError):
        print_info("\nInput closed. Shutting down.")
    finally:
        backup_service.stop_periodic_backup()
        if auth_service.is_logged_in():
            auth_service.logout()
        log_system_event("shutdown", "program exited")

    print_info("Thank you for using the Library Management System. Goodbye!")


if __name__ == "__main__":
    main()
