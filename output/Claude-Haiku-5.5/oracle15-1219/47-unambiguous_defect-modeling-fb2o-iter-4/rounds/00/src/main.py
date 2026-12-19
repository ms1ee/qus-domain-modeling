"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import APP_NAME, ensure_directories  # noqa: E402
from ui.menus import SessionEnded, run_main_menu  # noqa: E402
from utils.backup import backup_manager  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main():
    """Prepare the environment, report database status and run the main menu."""
    ensure_directories()
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    init_database(verbose=True)
    log_system_event("startup", f"{APP_NAME} started")
    backup_manager.start_auto_backup()
    try:
        run_main_menu()
    except SessionEnded:
        print("\nInput closed. Exiting the system.")
    except KeyboardInterrupt:
        print("\nInterrupted. Exiting the system.")
    finally:
        log_system_event("shutdown", f"{APP_NAME} stopped")
        db_manager.close_all()
    return 0


if __name__ == "__main__":
    sys.exit(main())
