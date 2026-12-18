"""Entry point of the Library Management System.

Run from the project root with: python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.settings import AUTO_BACKUP_INTERVAL_HOURS, DEFAULT_ADMIN_ID  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from utils.database import db_manager, ensure_default_admin, init_database  # noqa: E402
from utils.backup import backup_manager  # noqa: E402
from utils.logger import log_system_event  # noqa: E402
from ui.console import MenuExit  # noqa: E402
from ui.menus import main_menu  # noqa: E402


def main():
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    init_database(verbose=True)
    if ensure_default_admin():
        print(f"[INFO] Default administrator created (ID: {DEFAULT_ADMIN_ID}). "
              "Change its password after the first login or set LIBRARY_ADMIN_PASSWORD.")
    backup_manager.start_periodic(AUTO_BACKUP_INTERVAL_HOURS)
    log_system_event("startup", "Library management system started")
    try:
        main_menu()
    except MenuExit:
        pass
    finally:
        backup_manager.stop_periodic()
        db_manager.close_all()
        log_system_event("shutdown", "Library management system stopped")
    print("Thank you for using the Library Management System. Goodbye!")


if __name__ == "__main__":
    main()
