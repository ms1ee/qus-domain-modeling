"""Entry point for the Library Management System."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import ensure_directories  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from services.user_service import user_service  # noqa: E402
from ui.menus import main_menu, print_table_structure  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def report_database_status():
    """Report database connection status and table structure at startup."""
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode: {mode}")
    print(f"Database file: {db_manager.db_path}")
    init_ok = init_database()
    connected = db_manager.test_connection()
    if connected:
        print("Database connection: OK")
    else:
        print("Database connection: FAILED (the system will continue with limited functions)")
    if not init_ok:
        print("Warning: database tables could not be initialized. Check logs/system.log.")
    print_table_structure()


def main():
    print("Starting Library Management System...")
    for error in ensure_directories():
        print(f"Warning: could not create directory: {error}")
    report_database_status()
    user_service.ensure_default_admin()
    print("Default administrator student ID: admin (change its password after first login).")
    backup_service.start_periodic_backup()
    log_system_event("startup", "system started")
    try:
        main_menu()
    finally:
        backup_service.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("shutdown", "system stopped")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nGoodbye!")
