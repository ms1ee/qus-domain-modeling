"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from cli.console import ExitRequested  # noqa: E402
from cli.main_menu import run_main_menu  # noqa: E402


def main():
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    init_database(verbose=True)
    backup_service.start_auto_backup()
    log_system_event("STARTUP", "Library Management System started")
    try:
        run_main_menu()
    except (ExitRequested, KeyboardInterrupt):
        print("\nInterrupted. Exiting...")
    except Exception as exc:
        log_error("MAIN", f"unexpected error: {exc}")
        print("[Error] An unexpected error occurred. Details were written to the log file.")
    finally:
        backup_service.stop_auto_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "Library Management System stopped")
        print("Goodbye!")


if __name__ == "__main__":
    main()
