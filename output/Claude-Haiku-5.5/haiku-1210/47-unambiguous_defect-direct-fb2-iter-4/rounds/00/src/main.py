"""Entry point of the Library Management System. Run with: python src/main.py"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import BACKUP_INTERVAL_HOURS, ensure_directories  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from ui.app import run  # noqa: E402
from ui.console import ExitRequested, print_header  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def startup_report():
    """Report database connection status and table structures."""
    print_header("DATABASE INITIALIZATION")
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode : {mode}")
    print(f"Database file : {db_manager.db_path}")
    if db_manager.test_connection():
        print("Connection    : OK")
    else:
        print("Connection    : FAILED - check the database path and file permissions.")
    if init_database():
        print("Schema check  : user, book and user_book tables are ready.")
    else:
        print("Schema check  : FAILED - tables could not be created.")
    for table in ("user", "book", "user_book"):
        columns = db_manager.get_table_structure(table)
        print(f"\nTable '{table}':")
        if not columns:
            print("  (structure unavailable)")
        for column in columns:
            flag = "PK" if column.get("pk") else ""
            print(f"  - {column['name']:<14} {str(column['type']):<14} {flag}")


def main():
    ensure_directories()
    log_system_event("STARTUP", "Library Management System starting")
    try:
        startup_report()
        backup_service.start_periodic_backup(BACKUP_INTERVAL_HOURS)
        run()
    except ExitRequested:
        print("\nInput closed. Exiting.")
    except Exception as exc:  # keep the failure friendly and logged
        log_error("MAIN", repr(exc))
        print("An unexpected error occurred. Details were written to logs/system.log.")
    finally:
        backup_service.stop_periodic_backup()
        log_system_event("SHUTDOWN", "Library Management System stopped")
        db_manager.close_all()
    print("Goodbye!")


if __name__ == "__main__":
    main()
