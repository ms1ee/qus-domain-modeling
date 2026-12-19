"""Library Management System entry point. Run with: python src/main.py"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from services.user_service import user_service  # noqa: E402
from ui.console import InputAborted  # noqa: E402
from ui.menus import main_menu  # noqa: E402
from utils.database import db_manager, get_table_structure, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def startup():
    """Report database status, verify the schema and show table structures."""
    print("Starting Library Management System...")
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode : {mode}")
    print(f"Database file : {db_manager.db_path}")
    if db_manager.test_connection():
        print("Database status: connected")
    else:
        print("Database status: CONNECTION FAILED - check the database path and permissions.")
    if init_database():
        print("Schema check  : user, book and user_book tables are ready.")
    else:
        print("Schema check  : FAILED - see logs/system.log")
    for table in ("user", "book", "user_book"):
        columns = ", ".join(f"{row['name']} {row['type']}" for row in get_table_structure(table))
        print(f"  {table}: {columns}")
    if user_service.ensure_default_admin():
        print("Default administrator created: student ID 'admin', password 'admin123'. "
              "Please change this password after first login.")
    backup_service.start_periodic_backup()


def main():
    try:
        startup()
    except Exception as exc:  # startup problems must not stop the program
        log_error("STARTUP", repr(exc))
        print(f"Warning: startup check failed ({exc}). Some functions may be unavailable.")
    log_system_event("STARTUP", "system started")
    try:
        main_menu()
    except (InputAborted, KeyboardInterrupt, EOFError):
        print("\nInput closed.")
    finally:
        backup_service.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "system stopped")
    print("Goodbye!")


if __name__ == "__main__":
    main()
