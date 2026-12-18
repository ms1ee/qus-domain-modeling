"""Entry point of the Library Management System. Run with: python main.py (from the project root or src/)."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import ensure_directories  # noqa: E402
from services.auth_service import auth_service  # noqa: E402
from ui.console import ExitProgram  # noqa: E402
from ui.menus import main_menu  # noqa: E402
from utils.backup import backup_database, start_periodic_backup, stop_periodic_backup  # noqa: E402
from utils.database import init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def run():
    ensure_directories()
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    print("Library Management System - starting up")

    if not init_database(verbose=True):
        print("Database initialization failed. See logs/system.log for details.")
        return 1

    start_periodic_backup()
    log_system_event("STARTUP", f"database mode={db_mode_manager.current_mode}")
    try:
        main_menu()
    except ExitProgram:
        print("\nInput closed. Exiting.")
    except KeyboardInterrupt:
        print("\nInterrupted by user. Exiting.")
    finally:
        if auth_service.is_logged_in():
            auth_service.logout()
        stop_periodic_backup()
        backup_database(reason="shutdown")
        log_system_event("SHUTDOWN", "system stopped")
    print("Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(run())
