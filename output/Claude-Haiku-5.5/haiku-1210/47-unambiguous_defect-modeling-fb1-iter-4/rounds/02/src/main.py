"""Entry point of the Library Management System (run: python main.py)."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.console import ExitProgram  # noqa: E402
from cli.menus import main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def startup():
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode: {mode}")
    ready = init_database()
    if not ready:
        print("Warning: the database is not ready. Some functions may not work.")
    backup_service.start_periodic_backup()
    log_system_event("STARTUP", f"system started (database ready={ready})")
    return ready


def main():
    try:
        startup()
        main_menu()
    except (ExitProgram, KeyboardInterrupt):
        print("\nExiting Library Management System. Goodbye!")
    except Exception as exc:
        log_error("MAIN", repr(exc))
        print("A fatal error occurred. Details were written to logs/system.log.")
    finally:
        backup_service.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "system stopped")


if __name__ == "__main__":
    main()
