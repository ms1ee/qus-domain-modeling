"""Entry point of the command-line Library Management System.

Run from the project root (the parent directory of src/):
    python src/main.py
"""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import APP_NAME, APP_VERSION  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from services.user_service import user_service  # noqa: E402
from ui.console import ExitProgram  # noqa: E402
from ui.main_menu import run_main_menu  # noqa: E402
from utils.database import DatabaseError, db_manager  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def startup():
    """Initialise the database, report its status and prepare default data."""
    print(f"Starting {APP_NAME} v{APP_VERSION}...")
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode: {mode}")

    if db_manager.test_connection():
        print(f"Database connection: OK ({db_manager.db_path})")
    else:
        print(f"Database connection: FAILED ({db_manager.db_path}). "
              "Some features may be unavailable.")

    try:
        db_manager.init_tables()
        for table in ("user", "book", "user_book"):
            columns = db_manager.get_table_structure(table)
            print(f"Table '{table}' is available with {len(columns)} columns.")
    except (DatabaseError, ValueError) as exc:
        log_error("startup", f"table initialisation failed: {exc}")
        print("Warning: database tables could not be verified.")

    ok, message = user_service.ensure_default_admin()
    if ok:
        print(message)

    backup_path = backup_service.check_and_run_daily_backup()
    if backup_path:
        print(f"Automatic backup created: {backup_path}")
    backup_service.start_periodic_backup()
    log_system_event("STARTUP", f"{APP_NAME} v{APP_VERSION} started")


def main():
    try:
        startup()
    except Exception as exc:  # startup must not crash without a friendly message
        log_error("startup", f"{type(exc).__name__}: {exc}")
        print("Startup encountered an error. Check logs/system.log for details.")

    try:
        run_main_menu()
    except (KeyboardInterrupt, EOFError, ExitProgram):
        print("\nGoodbye!")
    except Exception as exc:  # last-resort guard so the program ends gracefully
        log_error("main loop", f"{type(exc).__name__}: {exc}")
        print("An unexpected error occurred. The system will shut down safely.")
    finally:
        backup_service.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "system stopped")


if __name__ == "__main__":
    main()
