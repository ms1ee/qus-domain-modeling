"""Entry point of the Library Management System.

Run with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli import main_menu  # noqa: E402
from cli.helpers import ExitProgram, print_error, print_header, print_info  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main():
    print_header("Library Management System")
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print_info(f"Database mode: {mode}")

    if not init_database(verbose=True):
        print_error("The system cannot start without a usable database. "
                    "Check the configuration and try again.")
        return 1

    backup_service.start_auto_backup()
    log_system_event("STARTUP", "Library Management System started")
    try:
        main_menu.run()
    except ExitProgram:
        pass
    finally:
        backup_service.stop_auto_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "Library Management System stopped")
    print("Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
