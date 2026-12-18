"""Entry point for the Library Management System.

Run from the project root:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.common import ExitRequested  # noqa: E402
from cli.main_menu import run_main_menu  # noqa: E402
from cli.views import print_database_status  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import ensure_directories  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def start_up():
    ensure_directories()
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    print("=" * 64)
    print("Library Management System - starting up")
    print_database_status()
    backup_service.start_auto_backup()


def main() -> int:
    exit_code = 0
    try:
        start_up()
        log_system_event("SYSTEM_START", "application started")
        run_main_menu()
    except ExitRequested:
        pass
    except KeyboardInterrupt:
        print("\nInterrupted by user.")
    except Exception as exc:  # the program must not crash
        log_error("SYSTEM", f"unexpected error: {exc}")
        print("An unexpected error occurred. Details were written to logs/system.log.")
        exit_code = 1
    finally:
        log_system_event("SYSTEM_STOP", "application stopped")
    print("Thank you for using the Library Management System. Goodbye!")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
