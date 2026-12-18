"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
"""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.menus import main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import APP_NAME, APP_VERSION, BACKUP_INTERVAL_SECONDS, ensure_directories  # noqa: E402
from services.data_service import data_service  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def report_database_status():
    """Report connection status and table structure. Returns True when the database is usable."""
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode   : {mode}")
    print(f"Database file   : {db_manager.db_path}")
    if not db_manager.test_connection():
        print("Database connection: FAILED. Check the database path and file permissions.")
        return False
    print("Database connection: OK")
    if not init_database():
        print("Database initialization failed. See logs/system.log for details.")
        return False
    print("Table structure:")
    all_present = True
    for table, columns in db_manager.get_table_info().items():
        if not columns:
            print(f"  {table}: MISSING")
            all_present = False
            continue
        print(f"  {table}:")
        for column in columns:
            pk_flag = " (PK)" if column["pk"] else ""
            print(f"     - {column['name']:<14} {column['type'] or 'TEXT'}{pk_flag}")
    return all_present


def main():
    print(f"=== {APP_NAME} v{APP_VERSION} ===")
    ensure_directories()
    if not report_database_status():
        print("Cannot start: the database is not available.")
        return 1

    data_service.start_auto_backup(BACKUP_INTERVAL_SECONDS)
    log_system_event("STARTUP", f"{APP_NAME} v{APP_VERSION} started")
    exit_code = 0
    try:
        main_menu()
    except (KeyboardInterrupt, EOFError):
        print("\nInput closed. Exiting.")
    except Exception as exc:  # last-resort handler so the program ends cleanly
        log_error("main", str(exc))
        print("A fatal error occurred. See logs/system.log for details.")
        exit_code = 1
    finally:
        data_service.stop_auto_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "system stopped")
    print("Goodbye!")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
