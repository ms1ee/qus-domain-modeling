"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from cli.console import ExitRequested  # noqa: E402
from cli.menus import run_main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import report_database_status  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main():
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    report_database_status()
    backup_service.start_auto_backup()
    log_system_event("startup", "system started")
    print("\nWelcome to the Library Management System!")
    try:
        run_main_menu()
    except (ExitRequested, KeyboardInterrupt):
        pass
    finally:
        backup_service.stop_auto_backup()
        log_system_event("shutdown", "system stopped")
        print("Goodbye!")


if __name__ == "__main__":
    main()
