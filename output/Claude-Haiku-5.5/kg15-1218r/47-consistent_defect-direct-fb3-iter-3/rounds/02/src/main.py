"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import ensure_directories  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from ui.console import ExitRequested  # noqa: E402
from ui.menus import run_main_menu  # noqa: E402
from utils.database import init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def main():
    print("=" * 62)
    print(" Library Management System")
    print("=" * 62)
    try:
        ensure_directories()
    except OSError as exc:
        log_error("STARTUP", f"cannot create directories: {exc}")
        print(f"[ERROR] Cannot create data/log directories: {exc}")
        return 1

    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode: {mode}")
    if not init_database(verbose=True):
        print("[ERROR] Database is not ready. Check the database file and logs/system.log.")
        return 1

    log_system_event("STARTUP", "application started")
    backup_service.start_auto_backup()
    try:
        run_main_menu()
    except ExitRequested:
        pass
    except KeyboardInterrupt:
        pass
    except Exception as exc:  # last-resort guard so the program exits gracefully
        log_error("FATAL", repr(exc))
        print("[ERROR] An unexpected error occurred. See logs/system.log.")
        return 1
    finally:
        backup_service.stop_auto_backup()
        log_system_event("SHUTDOWN", "application stopped")
        print("\nGoodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
