"""Entry point for the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.console import ExitProgram, print_title, show_error  # noqa: E402
from cli.main_menu import run_main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import ensure_directories  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main():
    print_title("Library Management System")
    if not ensure_directories():
        show_error("Some output directories could not be created. Check file permissions.")

    db_mode_manager.select_database_mode(prefer_sqlite=True)
    log_system_event("startup", "system starting")

    if not init_database():
        show_error("Database initialization reported problems. See the messages above and logs/system.log.")

    backup_service.start_periodic_backup()

    try:
        run_main_menu()
    except ExitProgram:
        pass
    except KeyboardInterrupt:
        print()
    finally:
        db_manager.close_all()
        log_system_event("shutdown", "system stopped")
    print("Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
