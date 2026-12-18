"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.console import EXIT  # noqa: E402
from cli.main_menu import run_main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import FILE_PATHS, ensure_directories  # noqa: E402
from utils.backup import backup_manager  # noqa: E402
from utils.database import db_manager, describe_tables  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def startup():
    """Connect to the database, report its status and start periodic backups. Returns True if connected."""
    ensure_directories()
    print("=" * 60)
    print("  LIBRARY MANAGEMENT SYSTEM")
    print("=" * 60)
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    connected = db_manager.test_connection()
    print(f"Database mode   : {mode}")
    print(f"Database file   : {db_manager.db_path}")
    print(f"Connection      : {'OK' if connected else 'FAILED'}")
    if not connected:
        print("Could not connect to the database. Check the data directory and file permissions.")
        log_error("startup", "database connection failed")
        return False
    print("Table structure:")
    for table, columns in describe_tables().items():
        if not columns:
            print(f"  {table}: (not accessible)")
            continue
        description = ", ".join(f"{col['name']} {col['type']}" for col in columns)
        print(f"  {table}: {description}")
    backup_manager.start_periodic_backup()
    log_system_event("startup", f"database={db_manager.db_path} log={FILE_PATHS['log_file']}")
    return True


def main():
    try:
        if not startup():
            return 1
        print("\nType '?' at any menu for shortcut keys. Choose 'h' on the main menu for help.")
        run_main_menu()
    except SystemExit:
        pass
    except Exception as exc:  # last-resort safety net
        log_error("main", repr(exc))
        print("An unexpected error occurred. Please check the system log.")
        return 1
    finally:
        log_system_event("shutdown", "program ended")
        print("\nThank you for using the Library Management System. Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
