"""Entry point of the Library Management System.

Run with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import ensure_directories  # noqa: E402
from utils.database import db_manager  # noqa: E402
from utils.logger import log_system_event  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from cli.menu import (  # noqa: E402
    ExitProgram,
    InputClosed,
    print_error,
    print_header,
    print_info,
    print_success,
)
from cli.main_menu import run_main_menu  # noqa: E402


def startup():
    """Prepare directories, select the database mode and report connection status."""
    ensure_directories()
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print_header("LIBRARY MANAGEMENT SYSTEM")
    print_info(f"Database mode: {mode}")
    if db_manager.initialize() and db_manager.test_connection():
        print_success(f"Database connected: {db_manager.db_path}")
        for table, columns in db_manager.describe_tables().items():
            names = ", ".join(f"{c['name']} ({c['type'] or 'ANY'})" for c in columns)
            print_info(f"Table '{table}': {names or 'structure unavailable'}")
    else:
        print_error("Database connection failed. Check the database path and permissions.")
    backup_service.start_auto_backup()
    log_system_event("STARTUP", "Library management system started")


def main():
    startup()
    try:
        run_main_menu()
    except ExitProgram:
        pass
    except (InputClosed, KeyboardInterrupt):
        print()
    finally:
        backup_service.stop_auto_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "Library management system stopped")
    print_info("Thank you for using the Library Management System. Goodbye!")


if __name__ == "__main__":
    main()
