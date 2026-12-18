"""Entry point of the Library Management System: run with `python src/main.py`."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import ensure_directories  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from ui.console import print_banner  # noqa: E402
from ui.main_menu import run_main_menu  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def startup():
    ensure_directories()
    print_banner("LIBRARY MANAGEMENT SYSTEM")
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode: {mode}")
    init_database()
    if not backup_service.list_backups():
        backup_service.create_backup()
    backup_service.start_periodic_backup()
    log_system_event("STARTUP", f"system started with {mode} database at {db_manager.db_path}")


def main():
    try:
        startup()
    except Exception as exc:  # startup problems must not crash the program
        log_error("STARTUP", repr(exc))
        print("Startup encountered a problem; see logs/system.log. Continuing with limited functionality.")
    try:
        run_main_menu()
    except (KeyboardInterrupt, EOFError):
        print("\nInput closed.")
    except Exception as exc:
        log_error("MAIN", repr(exc))
        print("An unexpected error occurred. Please check logs/system.log.")
    finally:
        backup_service.stop_periodic_backup()
        log_system_event("SHUTDOWN", "system stopped")
        db_manager.close_all()
    print("Goodbye!")


if __name__ == "__main__":
    main()
