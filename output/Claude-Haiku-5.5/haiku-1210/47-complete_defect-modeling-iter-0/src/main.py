"""Entry point for the Library Management System.

Run from the project root with: python src/main.py
"""
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from cli.console import print_header, print_table  # noqa: E402
from cli.main_menu import run_main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import ensure_directories  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from services.user_service import user_service  # noqa: E402
from utils.database import DatabaseError, db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def startup():
    """Check the database, report its status and prepare the system."""
    print_header("LIBRARY MANAGEMENT SYSTEM - STARTUP")
    if not ensure_directories():
        print("  Warning: some output directories could not be created.")

    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"  Database mode : {mode}")
    print(f"  Database file : {db_manager.db_path}")
    connected = db_manager.test_connection()
    print(f"  Connection    : {'OK' if connected else 'FAILED'}")
    if not init_database():
        print("  Warning: database initialization failed; some features may be unavailable.")

    for table in ("user", "book", "user_book"):
        try:
            columns = db_manager.get_table_structure(table)
            print(f"  Table '{table}': accessible ({len(columns)} columns)")
            print_table(
                ["Column", "Type", "NotNull", "Default", "PK"],
                [[c["name"], c["type"], c["notnull"], c["dflt_value"], c["pk"]] for c in columns],
            )
        except DatabaseError as exc:
            print(f"  Table '{table}': NOT accessible ({exc})")

    if user_service.ensure_default_admin():
        print("  Default administrator account: 'admin' (see Help > Default administrator account)")
    backup_service.start_periodic_backup()
    log_system_event("STARTUP", f"System started (database {db_manager.db_path})")


def main():
    try:
        startup()
        run_main_menu()
    except KeyboardInterrupt:
        print("\nInterrupted by user.")
    finally:
        backup_service.stop_periodic_backup()
        log_system_event("SHUTDOWN", "System stopped")
        print("Goodbye!")


if __name__ == "__main__":
    main()
