"""Entry point for the Library Management System (run: python main.py from the project or src directory)."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)


def start():
    from cli.console import ExitApplication
    from cli.menus import show_main_menu
    from config.database_mode import db_mode_manager
    from config.settings import (
        AUTO_BACKUP_INTERVAL_SECONDS,
        DEFAULT_ADMIN_ID,
        ensure_directories,
    )
    from services.data_service import data_service
    from utils.database import TABLE_NAMES, db_manager
    from utils.logger import log_system_event

    print("=" * 64)
    print("LIBRARY MANAGEMENT SYSTEM".center(64))
    print("=" * 64)

    if not ensure_directories():
        print("Warning: some output directories could not be created.")

    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode      : {mode}")
    connected = db_manager.test_connection()
    print(f"Database file      : {db_manager.db_path}")
    print(f"Database connection: {'OK' if connected else 'FAILED'}")
    if connected:
        for table in TABLE_NAMES:
            columns = db_manager.get_table_info(table)
            status = f"ready ({len(columns)} columns)" if columns else "missing"
            print(f"  table '{table}': {status}")
    else:
        print("Warning: the database is unavailable. Some functions will not work.")
    print(f"Default administrator account: '{DEFAULT_ADMIN_ID}' "
          "(change its password after first use).")

    if data_service.start_auto_backup(AUTO_BACKUP_INTERVAL_SECONDS):
        log_system_event("STARTUP", "automatic backup scheduler started")

    try:
        show_main_menu()
    except ExitApplication:
        pass
    finally:
        db_manager.close_all()
    print("Goodbye!")


if __name__ == "__main__":
    try:
        start()
    except KeyboardInterrupt:
        print("\nInterrupted. Goodbye!")
