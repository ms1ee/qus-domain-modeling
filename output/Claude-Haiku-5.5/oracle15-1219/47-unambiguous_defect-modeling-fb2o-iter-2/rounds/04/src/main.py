"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import BACKUP_INTERVAL_SECONDS, ensure_directories  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from ui.menus import main_menu, show_table_structures  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def startup():
    """Connect to the database, report status, and prepare background services."""
    ensure_directories()
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print("=" * 60)
    print("  Library Management System")
    print("=" * 60)
    print(f"Database mode : {mode}")
    print(f"Database file : {db_manager.db_path}")

    if not db_manager.test_connection():
        print("Database connection: FAILED (check the database path and file permissions).")
        return False
    print("Database connection: OK")

    if not init_database():
        print("Database initialization: FAILED (see logs/system.log).")
        return False
    print("Database initialization: OK")
    show_table_structures()

    backup_service.backup_database()
    backup_service.start_periodic_backup(BACKUP_INTERVAL_SECONDS)
    log_system_event("startup", f"mode={mode} path={db_manager.db_path}")
    return True


def main():
    try:
        if not startup():
            print("Startup aborted. Please fix the problem above and try again.")
            return 1
        main_menu()
    except (KeyboardInterrupt, EOFError):
        print("\nInterrupted.")
    log_system_event("shutdown", "normal")
    print("Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
