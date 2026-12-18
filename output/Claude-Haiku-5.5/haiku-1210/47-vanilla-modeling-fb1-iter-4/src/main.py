"""Entry point of the Library Management System.

Run with:  python src/main.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import ensure_directories  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from ui.console import ExitProgram  # noqa: E402
from ui.menus import main_menu  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main():
    ensure_directories()
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    print("Starting Library Management System...")
    if not init_database():
        print("[!] Database initialisation reported problems. Some functions may be unavailable.")
    backup_service.start_auto_backup()
    log_system_event("STARTUP", "system started")
    try:
        main_menu()
    except (ExitProgram, KeyboardInterrupt):
        print()
    log_system_event("SHUTDOWN", "system stopped")
    db_manager.close_all()
    print("Thank you for using the Library Management System. Goodbye!")


if __name__ == "__main__":
    main()
