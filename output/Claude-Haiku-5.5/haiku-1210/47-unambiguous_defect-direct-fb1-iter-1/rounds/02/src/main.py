"""Entry point for the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.console import MenuExit  # noqa: E402
from cli.main_menu import run_main_menu, show_database_status  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import ensure_directories  # noqa: E402
from utils.backup import backup_manager  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def main():
    exit_code = 0
    print("=" * 64)
    print(" Library Management System")
    print("=" * 64)
    try:
        ensure_directories()
        db_mode_manager.select_database_mode(prefer_sqlite=True)
        show_database_status()
        print("Default administrator: student ID 'admin' (please change the password after first login).")
        backup_manager.start_periodic_backup()
        log_system_event("startup", "system started")
        run_main_menu()
    except (MenuExit, KeyboardInterrupt):
        print("\nInput closed. Exiting.")
    except Exception as exc:  # keep failures friendly
        log_error("main", f"{type(exc).__name__}: {exc}")
        print("A fatal error occurred. Details were written to logs/system.log.")
        exit_code = 1
    finally:
        backup_manager.stop_periodic_backup()
        log_system_event("shutdown", "system stopped")
    print("Goodbye!")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
