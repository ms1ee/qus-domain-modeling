"""Entry point of the library management system.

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
from ui.menus import main_menu  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main():
    ensure_directories()
    print("Library Management System starting...")
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode: {mode}")

    if not init_database(verbose=True):
        print("The system cannot run without a working database. Exiting.")
        return 1

    backup_service.start_periodic_backup()
    log_system_event("startup", f"database={db_manager.db_path}")

    try:
        main_menu()
    except (KeyboardInterrupt, EOFError):
        print("\nInput interrupted.")
    finally:
        log_system_event("shutdown", "system stopped")
        backup_service.stop_periodic_backup()
        db_manager.close_all()
    print("Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
