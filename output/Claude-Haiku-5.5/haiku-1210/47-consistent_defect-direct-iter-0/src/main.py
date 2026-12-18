"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cli.main_menu import run_main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import APP_VERSION  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import (check_tables_accessible, db_manager,  # noqa: E402
                            describe_tables, init_database)
from utils.logger import log_error, log_system_event  # noqa: E402


def report_database_status():
    """Print the database connection status, table accessibility and table structure."""
    print("Checking database connection...")
    if db_manager.test_connection():
        print(f"[OK] Connected to {db_mode_manager.mode} database: {db_manager.db_path}")
    else:
        print(f"[ERROR] Cannot connect to database: {db_manager.db_path}")
        print("        The system will run, but database operations will fail.")
        return False
    for table, accessible in check_tables_accessible().items():
        print(f"  table '{table}': {'accessible' if accessible else 'NOT accessible'}")
    print("Table structure:")
    for line in describe_tables():
        print("  " + line)
    return True


def main():
    print(f"Library Management System v{APP_VERSION}")
    try:
        db_mode_manager.select_database_mode(prefer_sqlite=True)
        init_database()
        report_database_status()
        backup_service.start_auto_backup()
        log_system_event("startup", f"version={APP_VERSION} db={db_manager.db_path}")
        run_main_menu()
    except (KeyboardInterrupt, EOFError):
        print("\nInterrupted. Exiting the system.")
    except Exception as exc:  # noqa: BLE001
        log_error("main", str(exc))
        print("A fatal error occurred. Details were written to logs/system.log.")
        return 1
    log_system_event("shutdown", "normal exit")
    db_manager.close_all()
    print("Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
