"""Entry point of the Library Management System.

Run with:  python src/main.py
"""
import os
import sys

# Make the src/ directory importable when the file is executed directly.
SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.console import ExitProgram  # noqa: E402
from cli.main_menu import run_main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import ensure_directories  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main():
    ensure_directories()
    log_system_event("STARTUP", "Library management system starting")

    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode: {mode}. {db_mode_manager.last_message}")
    if not init_database():
        print("The database is not available. Please check the configuration and try again.")
        log_system_event("STARTUP_FAILED", "Database initialisation failed")
        return 1

    backup_service.start_auto_backup()
    try:
        run_main_menu()
    except (ExitProgram, KeyboardInterrupt):
        pass
    finally:
        backup_service.stop_auto_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "Library management system stopped")
    print("Thank you for using the Library Management System. Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
