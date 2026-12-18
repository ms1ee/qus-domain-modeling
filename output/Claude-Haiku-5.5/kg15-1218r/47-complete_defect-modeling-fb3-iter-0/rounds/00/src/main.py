"""Entry point of the Library Management System.

Run with:  python src/main.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cli.menus import main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import ensure_directories  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main():
    ensure_directories()
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode: {mode}")
    if not init_database(verbose=True):
        print("The database is not available. Check the configuration and try again.")
        return 1

    backup_service.start_auto_backup()
    log_system_event("STARTUP", f"mode={mode}")
    print("\nWelcome to the Library Management System!")
    try:
        main_menu()
    except (EOFError, KeyboardInterrupt):
        print("\nSession interrupted.")
    finally:
        backup_service.stop_auto_backup()
        log_system_event("SHUTDOWN", "system stopped")
    print("Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
