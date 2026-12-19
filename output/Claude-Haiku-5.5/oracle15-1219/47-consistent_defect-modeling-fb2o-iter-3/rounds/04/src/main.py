"""Entry point for the Library Management System (command-line, SQLite)."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import ensure_directories  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from ui.console import print_error, print_info  # noqa: E402
from ui.menus import main_menu  # noqa: E402
from utils.database import init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main() -> int:
    ensure_directories()
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print_info(f"Database mode: {mode}")
    if not init_database():
        print_error("Database initialization failed. Check the database path and permissions, then restart.")
        return 1

    backup_service.start_auto_backup()
    log_system_event("startup", "Library Management System started")
    try:
        main_menu().run()
    except (KeyboardInterrupt, EOFError):
        print("\nInterrupted. Exiting...")
    finally:
        backup_service.stop_auto_backup()
        log_system_event("shutdown", "Library Management System stopped")
    print("Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
