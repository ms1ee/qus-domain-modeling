"""Entry point for the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import ensure_directories  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from ui.console import ExitApp, InputClosedError  # noqa: E402
from ui.menus import main_menu  # noqa: E402
from utils.database import init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main():
    ensure_directories()
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode: {mode}")
    init_database(verbose=True)
    backup_service.start_periodic_backup()
    log_system_event("startup", f"Library Management System started (database mode: {mode})")
    print("\nWelcome to the Library Management System!")
    try:
        main_menu.run()
    except (ExitApp, InputClosedError, KeyboardInterrupt):
        pass
    finally:
        backup_service.stop_periodic_backup()
        log_system_event("shutdown", "Library Management System stopped")
        print("Goodbye!")


if __name__ == "__main__":
    main()
