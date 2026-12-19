"""Entry point of the Library Management System. Run with: python src/main.py"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.console import ExitProgram  # noqa: E402
from cli.menus import build_main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import APP_NAME, BACKUP_INTERVAL_HOURS, ensure_directories  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def _startup():
    print(f"Starting {APP_NAME}...")
    try:
        ensure_directories()
    except OSError as exc:
        print(f"Warning: some output directories could not be created ({exc}).")
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    init_database()
    log_system_event("STARTUP", f"{APP_NAME} started with {db_mode_manager.mode} database")
    backup_service.start_periodic_backup(BACKUP_INTERVAL_HOURS)


def main():
    _startup()
    try:
        build_main_menu().run()
    except ExitProgram:
        pass
    except KeyboardInterrupt:
        print()
    finally:
        backup_service.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", f"{APP_NAME} stopped")
        print("Thank you for using the Library Management System. Goodbye!")


if __name__ == "__main__":
    main()
