"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.settings import APP_NAME, ensure_directories  # noqa: E402


def main() -> int:
    if sys.version_info < (3, 8):
        print("Python 3.8 or newer is required.")
        return 1

    ensure_directories()

    from config.database_mode import db_mode_manager
    from utils.backup import backup_manager
    from utils.database import db_manager, init_database
    from utils.logger import log_system_event
    from ui.console import ExitRequested
    from ui.main_menu import run_main_menu

    print(f"Welcome to {APP_NAME}")
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    init_database()
    backup_manager.start_periodic_backup()
    log_system_event("STARTUP", f"{APP_NAME} started")

    try:
        run_main_menu()
    except ExitRequested:
        pass
    finally:
        backup_manager.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", f"{APP_NAME} stopped")
    print("Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
