"""Entry point for the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.console import ExitRequested, print_error, print_header, print_info, print_success  # noqa: E402
from cli.main_menu import run_main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import DEFAULT_ADMIN_ID, ensure_directories  # noqa: E402
from services.data_service import AutoBackupScheduler  # noqa: E402
from utils.database import DatabaseError, db_manager, init_database, TABLES  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def report_database_status():
    """Check the connection, initialize the schema and print table structures."""
    print_header("Database Initialization")
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print_info(f"Database mode : {mode}")
    print_info(f"Database file : {db_manager.db_path}")
    if not db_manager.test_connection():
        print_error("Cannot connect to the database. Check the file path and permissions.")
        return False
    print_success("Database connection established.")
    if not init_database():
        print_error("Database initialization failed. See logs/system.log.")
        return False
    print_success(f"Tables accessible: {', '.join(TABLES)}")
    try:
        structure = db_manager.describe_tables()
    except DatabaseError as exc:
        print_error(f"Cannot read table structure: {exc}")
        return False
    for table in TABLES:
        print(f"\n  Table '{table}':")
        for col in structure.get(table, []):
            flags = []
            if col["pk"]:
                flags.append("PRIMARY KEY")
            if col["notnull"]:
                flags.append("NOT NULL")
            print(f"    - {col['name']:<14} {str(col['type']):<14} {' '.join(flags)}")
    return True


def main():
    ensure_directories()
    log_system_event("STARTUP", "Library Management System starting")
    exit_code = 0
    try:
        if not report_database_status():
            print_error("Exiting because the database is unavailable.")
            return 1
        print_info(
            f"Default administrator account: '{DEFAULT_ADMIN_ID}'. "
            "Please change its password after the first login."
        )
        scheduler = AutoBackupScheduler()
        scheduler.start()
        run_main_menu()
    except ExitRequested:
        print()
    except KeyboardInterrupt:
        print()
    except Exception as exc:  # last-resort protection
        log_error("main", str(exc))
        print_error("An unexpected error occurred. Details were written to logs/system.log.")
        exit_code = 1
    finally:
        db_manager.close_all()
        log_system_event("SHUTDOWN", "Library Management System stopped")
    print_success("Goodbye!")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
