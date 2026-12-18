"""Entry point of the Library Management System (SQLite edition)."""
import os
import sys

# Make the src/ packages importable when run as `python src/main.py` from any directory.
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import BACKUP_DIR, CHART_DIR, LOG_DIR  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from ui.console import ExitRequested  # noqa: E402
from ui.menus import main_menu  # noqa: E402
from utils.database import db_manager, describe_schema, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def _prepare_directories():
    for directory in (BACKUP_DIR, CHART_DIR, LOG_DIR):
        try:
            os.makedirs(directory, exist_ok=True)
        except OSError as exc:
            log_error("startup", f"cannot create {directory}: {exc}")
            print(f"Warning: cannot create directory {directory}: {exc}")


def startup_report():
    print("Initializing Library Management System...")
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode : {mode}")
    print(f"Database file : {db_manager.db_path}")
    if init_database():
        print("Schema check  : tables user, book and user_book are ready.")
    else:
        print("Schema check  : FAILED - some functions may be unavailable.")
    if db_manager.test_connection():
        print("Connection    : OK")
    else:
        print("Connection    : FAILED - check the database path and permissions.")
    for table, columns in describe_schema().items():
        print(f"Table '{table}':")
        for name, ctype, pk in columns:
            print(f"    {name:<14} {ctype or '-':<14} {'PRIMARY KEY' if pk else ''}")
    print()


def main():
    _prepare_directories()
    startup_report()
    if os.path.exists(db_manager.db_path):
        backup_service.backup_database()
    backup_service.start_periodic_backup()
    log_system_event("startup", "library system started")
    try:
        main_menu()
    except ExitRequested:
        print("\nExiting system.")
    except Exception as exc:  # keep the program from crashing on unexpected errors
        log_error("main", str(exc))
        print("An unexpected error occurred. Details were written to the system log.")
    finally:
        backup_service.stop_periodic_backup()
        db_manager.reset_pool()
        log_system_event("shutdown", "library system stopped")


if __name__ == "__main__":
    main()
