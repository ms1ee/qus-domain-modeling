"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import BACKUP_INTERVAL_HOURS, ensure_directories  # noqa: E402
from menus.base_menu import ExitRequested  # noqa: E402
from menus.main_menu import run_main_menu  # noqa: E402
from utils.backup import backup_manager  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def main():
    ensure_directories()
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode: {mode}")
    if not init_database(verbose=True):
        print("[WARN] The database is not ready. Some functions may fail; see logs/system.log.")
    log_system_event("startup", f"mode={mode}")
    backup_manager.start_periodic_backup(BACKUP_INTERVAL_HOURS)

    print("\nWelcome to the Library Management System.")
    try:
        run_main_menu()
    except (ExitRequested, KeyboardInterrupt):
        print()
    except Exception as exc:  # last-resort guard so the program ends cleanly
        log_error("main", str(exc))
        print("[X] An unexpected error occurred. Details were written to logs/system.log.")
    finally:
        backup_manager.stop()
        db_manager.close_all()
        log_system_event("shutdown", "normal")
    print("Thank you for using the Library Management System. Goodbye!")


if __name__ == "__main__":
    main()
