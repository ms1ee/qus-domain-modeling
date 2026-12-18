"""Entry point for the Library Management System.

Run from anywhere with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.console import ExitRequested  # noqa: E402
from cli.menus import main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def report_database_status() -> bool:
    """Connect to the database, make sure the schema exists and show its structure."""
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode : {mode} (SQLite)")
    print(f"Database file : {db_manager.db_path}")

    if not db_manager.test_connection():
        print("Database connection: FAILED - check that the data directory is writable.")
        return False
    print("Database connection: OK")

    if not init_database():
        print("Database initialisation: FAILED - see logs/system.log for details.")
        return False
    print("Database initialisation: OK")

    print("Table structure:")
    for table, columns in db_manager.get_table_structure().items():
        description = ", ".join(f"{col['name']} {col['type']}" for col in columns)
        print(f"  - {table}: {description}")
    return True


def main() -> int:
    print("=" * 66)
    print(" LIBRARY MANAGEMENT SYSTEM")
    print("=" * 66)
    try:
        if not report_database_status():
            print("Cannot start the system without a working database.")
            return 1
        log_system_event("STARTUP", "library management system started")
        backup_service.start_periodic_backup()
        main_menu()
    except ExitRequested:
        pass
    except (KeyboardInterrupt, EOFError):
        print("\nInterrupted by user.")
    except Exception as exc:  # last-resort guard so the program never crashes silently
        print(f"Unexpected error: {exc}. See logs/system.log for details.")
    finally:
        backup_service.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "library management system stopped")
    print("Thank you for using the Library Management System. Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
