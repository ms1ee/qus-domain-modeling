"""Entry point of the Library Management System command-line application.

Run from the project root with:  python src/main.py
"""
import sys

from cli.console import print_error, print_header, print_info, print_success
from cli.menus import build_main_menu
from config.database_mode import db_mode_manager
from config.settings import ensure_directories
from services.backup_service import backup_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_system_event


def report_startup():
    """Check the database connection and display table structure."""
    print_header("Library Management System - Startup")
    for path in ensure_directories():
        print_error(f"Could not create directory: {path}")
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print_info(f"Database mode: {mode}")
    if db_manager.test_connection():
        print_success(f"Database connection OK: {db_manager.db_path}")
    else:
        print_error("Database connection FAILED. Check the database file and its permissions.")
    try:
        tables = db_manager.describe_tables()
    except DatabaseError:
        tables = {}
        print_error("Could not read table structures.")
    for table, columns in tables.items():
        print(f"\nTable '{table}':")
        for column in columns:
            flag = "PRIMARY KEY" if column.get("pk") else ""
            print(f"  - {column['name']:<14} {(column.get('type') or 'TEXT'):<14} {flag}")


def main():
    try:
        report_startup()
        backup_service.start_periodic_backup()
        log_system_event("SYSTEM_START", "Library Management System started")
        build_main_menu().show()
    except (KeyboardInterrupt, EOFError):
        print_info("Input closed. Shutting down.")
    except Exception as exc:  # last-resort guard so the program fails gracefully
        log_error("MAIN", str(exc))
        print_error("An unexpected error occurred. See logs/system.log for details.")
        return 1
    finally:
        backup_service.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("SYSTEM_STOP", "Library Management System stopped")
    print_info("Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
