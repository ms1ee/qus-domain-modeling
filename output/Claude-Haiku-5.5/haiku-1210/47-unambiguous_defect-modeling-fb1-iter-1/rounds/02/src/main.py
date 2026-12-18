"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.console import ExitProgram  # noqa: E402
from cli.main_menu import run_main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import DEFAULT_ADMIN_ID, ensure_directories  # noqa: E402
from utils.backup_manager import backup_manager  # noqa: E402
from utils.database import db_manager  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def show_startup_status():
    print()
    print("=" * 64)
    print(" Library Management System")
    print("=" * 64)
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    connected = db_manager.test_connection()
    print(f"Database mode      : {db_mode_manager.get_mode()}")
    print(f"Database file      : {db_manager.db_path}")
    print(f"Database connection: {'OK' if connected else 'FAILED - check the database file and permissions'}")
    if connected:
        print("Table structure:")
        print(db_manager.describe_schema())
    print(f"Default administrator account: '{DEFAULT_ADMIN_ID}' (please change its password)")


def main():
    ensure_directories()
    show_startup_status()
    backup_manager.start_periodic_backup()
    log_system_event("startup", "library system started")
    try:
        run_main_menu()
    except (ExitProgram, EOFError, KeyboardInterrupt):
        print("\nExiting the system...")
    finally:
        backup_manager.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("shutdown", "library system stopped")
    print("Goodbye!")


if __name__ == "__main__":
    main()
