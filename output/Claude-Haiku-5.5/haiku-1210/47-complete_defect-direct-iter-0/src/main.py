"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

from config import settings
from config.database_mode import db_mode_manager
from services.data_service import data_service
from ui.menus import print_database_status, run_main_menu
from utils.database import db_manager, init_database
from utils.logger import log_error, log_system_event


def prepare_directories():
    for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
        path = settings.FILE_PATHS[key]
        try:
            os.makedirs(path, exist_ok=True)
        except OSError as exc:
            print(f"Warning: cannot create directory {path}: {exc}")


def startup():
    prepare_directories()
    print("Starting Library Management System...")
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    connected = db_mode_manager.switch_to_sqlite()
    if connected:
        print(f"Database connection: OK ({db_manager.db_path})")
    else:
        print("Database connection: FAILED. Check the database file and its permissions.")
    init_database(verbose=True)
    print_database_status()
    data_service.start_auto_backup()
    log_system_event("STARTUP", "system started")


def main():
    exit_code = 0
    try:
        startup()
        run_main_menu()
    except (KeyboardInterrupt, EOFError):
        print("\nInterrupted. Exiting.")
    except Exception as exc:
        log_error("main", repr(exc))
        print("A fatal error occurred. Details were written to logs/system.log.")
        exit_code = 1
    finally:
        data_service.stop_auto_backup()
        log_system_event("SHUTDOWN", "system stopped")
    print("Goodbye!")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
