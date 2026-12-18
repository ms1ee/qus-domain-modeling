"""Entry point of the Library Management System.

Run with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from ui.console import InputClosedError, print_error, print_info  # noqa: E402
from ui.main_menu import build_main_menu  # noqa: E402
from utils.backup_manager import backup_manager  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def main():
    print_info("Starting Library Management System...")
    db_mode_manager.select_database_mode(prefer_sqlite=True)

    if not init_database(verbose=True):
        print_error("Database initialisation failed. Check the database path and permissions.")
        return 1

    backup_manager.start_periodic_backup()
    log_system_event("SYSTEM_START", "Library Management System started")

    exit_code = 0
    try:
        build_main_menu().run()
    except InputClosedError:
        print("\nInput closed. Exiting.")
    except Exception as exc:  # the program must not crash on unexpected errors
        log_error("MAIN", repr(exc))
        print_error("An unexpected error occurred. Please check logs/system.log.")
        exit_code = 1
    finally:
        db_manager.close_all()
        log_system_event("SYSTEM_STOP", "Library Management System stopped")
    print("Goodbye!")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
