"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from cli.main_menu import build_main_menu  # noqa: E402
from config import settings  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def main():
    try:
        settings.ensure_directories()
    except OSError as exc:
        log_error("startup", f"cannot create directories: {exc}")
        print(f"Warning: some directories could not be created ({exc}).")

    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"\nLibrary Management System (database mode: {mode})")
    if not init_database(verbose=True):
        print("Warning: the database is not available. Some functions may fail until it is fixed.")

    backup_service.start_periodic_backup()
    log_system_event("startup", f"database={db_manager.db_path}")

    try:
        build_main_menu().run()
    except KeyboardInterrupt:
        print()
    finally:
        backup_service.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("shutdown", "application stopped")
    print("Goodbye!")


if __name__ == "__main__":
    main()
