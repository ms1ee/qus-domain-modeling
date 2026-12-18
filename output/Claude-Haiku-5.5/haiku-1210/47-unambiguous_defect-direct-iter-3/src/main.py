"""Entry point for the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.settings import ensure_directories  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from utils.database import init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402
from services.backup_service import auto_backup_scheduler  # noqa: E402
from ui.menus import main_menu  # noqa: E402


def main():
    ensure_directories()
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    init_database()
    auto_backup_scheduler.start()
    log_system_event("startup", "Library Management System started")
    try:
        main_menu()
    except (KeyboardInterrupt, EOFError):
        print("\nInput closed. Exiting.")
    finally:
        auto_backup_scheduler.stop()
        log_system_event("shutdown", "Library Management System stopped")
    print("Goodbye!")


if __name__ == "__main__":
    main()
