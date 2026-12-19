"""Entry point for the Library Management System."""
import os
import sys

PROJECT_SRC = os.path.dirname(os.path.abspath(__file__))
if PROJECT_SRC not in sys.path:
    sys.path.insert(0, PROJECT_SRC)

from cli.main_menu import run_main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import APP_NAME, APP_VERSION, ensure_directories  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def main():
    print(f"Starting {APP_NAME} v{APP_VERSION} ...")
    ensure_directories()
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    init_database(verbose=True)
    backup_service.start_auto_backup()
    log_system_event("startup", "System started")
    try:
        run_main_menu()
    except (KeyboardInterrupt, EOFError):
        print("\nInterrupted. Shutting down...")
    except Exception as exc:  # the program must not crash
        log_error("main", str(exc))
        print("An unexpected error occurred. Details were written to logs/system.log.")
    finally:
        backup_service.stop_auto_backup()
        db_manager.close_all()
        log_system_event("shutdown", "System stopped")
    print("Goodbye!")


if __name__ == "__main__":
    main()
