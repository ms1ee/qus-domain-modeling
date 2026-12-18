"""Entry point of the Library Management System.

Run with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import ensure_directories  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from ui.main_menu import run_main_menu  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main() -> int:
    ensure_directories()
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    init_database(verbose=True)
    log_system_event("STARTUP", "Library Management System started")
    backup_service.start_periodic_backup()
    try:
        run_main_menu()
    finally:
        log_system_event("SHUTDOWN", "Library Management System stopped")
        db_manager.close_all()
    return 0


if __name__ == "__main__":
    sys.exit(main())
