"""Entry point for the Library Management System.

Run from the project root with: python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import APP_NAME, ensure_directories  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from ui.console import ExitApplication  # noqa: E402
from ui.menus import main_menu  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def main():
    try:
        ensure_directories()
    except OSError as exc:
        log_error("startup", f"cannot create directories: {exc}")
        print("Warning: some data directories could not be created.")

    print(f"Starting {APP_NAME}...")
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode: {mode}")
    if not init_database(verbose=True):
        print("Database initialization failed. Check the database configuration and file permissions.")
        return 1

    backup_service.start_periodic_backup()
    log_system_event("STARTUP", f"{APP_NAME} started, mode={mode}")

    exit_code = 0
    try:
        main_menu()
    except ExitApplication:
        pass
    except KeyboardInterrupt:
        print()
    except Exception as exc:
        log_error("main", f"{type(exc).__name__}: {exc}")
        print("An unexpected error occurred. The system will shut down safely.")
        exit_code = 1
    finally:
        try:
            backup_service.stop_periodic_backup()
            backup_service.backup_database()
        except Exception as exc:
            log_error("shutdown_backup", f"{type(exc).__name__}: {exc}")
        db_manager.close_all()
        log_system_event("SHUTDOWN", f"{APP_NAME} stopped")

    print("Thank you for using the Library Management System. Goodbye!")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
