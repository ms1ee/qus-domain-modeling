"""Entry point for the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.main_menu import run_main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import APP_NAME, APP_VERSION  # noqa: E402
from utils.backup import backup_manager  # noqa: E402
from utils.database import init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main():
    print(f"Starting {APP_NAME} v{APP_VERSION} ...")
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    if not init_database():
        print("Database initialisation failed. Check the configuration and permissions. Exiting.")
        return 1
    backup_manager.start_periodic_backup()
    log_system_event("startup", f"{APP_NAME} v{APP_VERSION} started")
    try:
        run_main_menu()
    except (KeyboardInterrupt, EOFError):
        print("\nInterrupted.")
    finally:
        backup_manager.stop_periodic_backup()
        log_system_event("shutdown", f"{APP_NAME} stopped")
    print("Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
