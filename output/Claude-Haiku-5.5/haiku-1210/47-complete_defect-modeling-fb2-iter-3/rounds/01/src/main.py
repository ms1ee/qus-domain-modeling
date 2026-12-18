"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.main_menu import run_main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from utils.backup_manager import backup_manager  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main() -> None:
    print("Library Management System")
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode: {mode}")
    init_database(verbose=True)
    backup_manager.start_periodic_backup()
    log_system_event("startup", "system started")
    try:
        run_main_menu()
    except (KeyboardInterrupt, EOFError):
        print("\nInterrupted. Exiting safely.")
    finally:
        backup_manager.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("shutdown", "system stopped")


if __name__ == "__main__":
    main()
