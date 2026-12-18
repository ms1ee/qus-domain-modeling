"""Entry point for the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import APP_NAME  # noqa: E402
from cli.io_helpers import print_title  # noqa: E402
from cli.menus import MainMenu  # noqa: E402
from utils.backup import backup_manager  # noqa: E402
from utils.database import DatabaseError, db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def report_database_status():
    """Initialise the schema and clearly report the database connection status."""
    print_title("DATABASE INITIALIZATION")
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"  Database mode : {mode}")
    print(f"  Database file : {db_manager.db_path}")
    initialised = init_database()
    print(f"  Schema        : {'ready' if initialised else 'FAILED (see log)'}")
    if db_manager.test_connection():
        print("  Connection    : OK")
    else:
        print("  Connection    : FAILED - check the permissions of the data/ directory")
    try:
        structure = db_manager.get_table_structure()
        for table, columns in structure.items():
            names = ", ".join(c["name"] for c in columns)
            print(f"  Table '{table}' accessible ({len(columns)} columns): {names}")
    except DatabaseError as exc:
        print(f"  ! Could not read table structure: {exc}")
    print("  Default administrator account ID: admin (change its password after first login)")


def main():
    print(f"Welcome to the {APP_NAME}!")
    report_database_status()
    backup_manager.start_auto_backup()
    log_system_event("STARTUP", "system started")
    try:
        MainMenu().run()
    except KeyboardInterrupt:
        print("\nOperation interrupted.")
    finally:
        backup_manager.stop_auto_backup()
        log_system_event("SHUTDOWN", "system stopped")
        db_manager.close_all()
        print("Goodbye!")


if __name__ == "__main__":
    main()
