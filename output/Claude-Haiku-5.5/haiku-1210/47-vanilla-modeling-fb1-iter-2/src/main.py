"""Entry point for the Library Management System (run: python src/main.py)."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import ensure_directories  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from services.user_service import user_service  # noqa: E402
from ui.console import ExitProgram  # noqa: E402
from ui.main_menu import build_main_menu  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def startup_report() -> bool:
    """Report database status and table structures. Returns False if the DB is unusable."""
    print("=" * 60)
    print("  LIBRARY MANAGEMENT SYSTEM - starting up")
    print("=" * 60)
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode   : {mode}")
    if not db_manager.test_connection():
        print(f"Database status : FAILED to connect to {db_manager.db_path}")
        return False
    print(f"Database status : connected ({db_manager.db_path})")
    if not init_database():
        print("Database status : schema initialisation failed")
        return False
    structure = db_manager.describe_tables()
    for table, columns in structure.items():
        names = ", ".join(f"{col['name']} {col['type']}" for col in columns) or "(no columns found)"
        print(f"Table {table:<10}: {names}")
    return True


def main() -> int:
    try:
        ensure_directories()
    except OSError as exc:
        print(f"Warning: could not create output directories: {exc}")

    if not startup_report():
        print("Cannot start the system. Check the database settings and try again.")
        return 1

    if user_service.ensure_default_admin():
        print("A default administrator account was created: student ID 'admin', password 'admin123'.")
        print("Please change this password through User management after logging in.")

    backup_service.start_periodic_backup()
    log_system_event("STARTUP", "library management system started")
    try:
        build_main_menu().run()
    except (ExitProgram, KeyboardInterrupt):
        pass
    finally:
        backup_service.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "library management system stopped")
    print("Thank you for using the Library Management System. Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
