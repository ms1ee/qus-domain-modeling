"""Entry point of the Library Management System.

Run from the project root with:  PYTHONPATH=src python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import ensure_directories  # noqa: E402
from utils.database import init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402
from services.auth_service import auth_service  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from cli.common import MenuExit, print_header  # noqa: E402
from cli.menus import run_main_menu  # noqa: E402


def main():
    ensure_directories()
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    print_header("Library Management System")
    if not init_database(verbose=True):
        print("Database initialization failed. Check the database settings and try again.")
        return 1
    print("  Default administrator: student ID 'admin' (change the password after first login).")
    backup_service.start_periodic_backup()
    log_system_event("startup", "Library Management System started")
    try:
        run_main_menu()
    except MenuExit:
        pass
    except KeyboardInterrupt:
        print("\nInterrupted by user.")
    finally:
        auth_service.logout()
        backup_service.stop_periodic_backup()
        log_system_event("shutdown", "Library Management System stopped")
    print("Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
