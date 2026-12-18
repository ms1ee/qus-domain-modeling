"""Entry point for the Library Management System.

Run with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.console import ExitProgram  # noqa: E402
from cli.main_menu import run_main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import ensure_directories  # noqa: E402
from services.user_service import user_service  # noqa: E402
from utils.backup import backup_manager  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def startup():
    """Prepare directories, database and default administrator. Returns True if the DB is usable."""
    ensure_directories()
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    usable = init_database(verbose=True)
    if usable and user_service.ensure_default_admin():
        print("[INFO] A default administrator was created: ID 'admin', password 'admin123'.")
        print("[INFO] Please log in and change this password as soon as possible.")
    if usable:
        backup_manager.start_periodic_backup()
    log_system_event("STARTUP", f"system started, database usable={usable}")
    return usable


def main():
    try:
        if not startup():
            print("The database is not available. Check the configuration and try again.")
            return 1
        run_main_menu()
    except ExitProgram:
        pass
    except (EOFError, KeyboardInterrupt):
        print("\nInput closed or interrupted.")
    finally:
        backup_manager.stop()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "system stopped")
    print("Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
