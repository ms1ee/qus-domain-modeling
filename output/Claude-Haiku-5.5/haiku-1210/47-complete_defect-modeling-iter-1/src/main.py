"""Entry point of the Library Management System.

Run with: python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import APP_VERSION  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from ui.console import SessionInterrupted  # noqa: E402
from ui.menus import main_menu  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main():
    print("=" * 60)
    print(f" Library Management System v{APP_VERSION}")
    print("=" * 60)
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    if not init_database():
        print("The system cannot start without a working database. Check the messages above.")
        return 1
    backup_service.start_periodic_backup()
    log_system_event("startup", f"version={APP_VERSION}; mode={db_mode_manager.get_mode()}")
    try:
        main_menu()
    except SessionInterrupted:
        print("\nInput closed. Shutting down.")
    finally:
        backup_service.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("shutdown", "normal")
    print("Thank you for using the Library Management System. Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
