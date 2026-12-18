"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
"""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import ensure_directories  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from ui.console import ExitProgram  # noqa: E402
from ui.main_menu import run_main_menu  # noqa: E402
from utils.database import db_manager, describe_tables, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def report_database_status():
    """Print database mode, connection status and table structure."""
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode: {mode}")
    if init_database():
        print("Database initialisation: OK")
    else:
        print("Database initialisation: FAILED (see logs/system.log)")
    if db_manager.test_connection():
        print(f"Database connection: OK ({db_manager.db_path})")
    else:
        print("Database connection: FAILED. Check the database file and permissions.")
    print("Table structure:")
    for table, columns in describe_tables().items():
        if not columns:
            print(f"  {table}: missing or unreadable")
            continue
        print(f"  {table}:")
        for column in columns:
            details = []
            if column.get("pk"):
                details.append("PRIMARY KEY")
            if column.get("notnull"):
                details.append("NOT NULL")
            suffix = (" " + " ".join(details)) if details else ""
            print(f"    - {column.get('name')} {column.get('type')}{suffix}")


def main():
    ensure_directories()
    exit_code = 0
    try:
        print("=" * 60)
        print("LIBRARY MANAGEMENT SYSTEM".center(60))
        print("=" * 60)
        report_database_status()
        backup_service.start_periodic_backup()
        log_system_event("startup", "system started")
        run_main_menu()
    except ExitProgram:
        pass
    except KeyboardInterrupt:
        print("\nInterrupted.")
    except Exception as exc:  # last line of defence: never show a traceback
        log_error("main", repr(exc))
        print("A fatal error occurred. Please check logs/system.log for details.")
        exit_code = 1
    finally:
        log_system_event("shutdown", "system stopped")
        db_manager.close_all()
        print("Thank you for using the Library Management System. Goodbye!")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
