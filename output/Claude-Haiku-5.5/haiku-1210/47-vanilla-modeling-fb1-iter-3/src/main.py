"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.console import InputAborted  # noqa: E402
from cli.menus import main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import APP_VERSION, ensure_directories  # noqa: E402
from utils.backup import backup_manager  # noqa: E402
from utils.database import init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main():
    ensure_directories()
    db_mode_manager.select_database_mode(prefer_sqlite=True)

    if not init_database():
        print("[ERROR] Database initialization failed. Check file permissions and the database path.")
        return 1

    backup_manager.start_periodic_backup()
    log_system_event("startup", f"Library system {APP_VERSION} started")
    print("\nWelcome to the Library Management System.")

    try:
        main_menu()
    except (InputAborted, KeyboardInterrupt):
        print("\nInput closed. Shutting down.")
    finally:
        backup_manager.stop_periodic_backup()
        log_system_event("shutdown", "Library system stopped")

    print("Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
