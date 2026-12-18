"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.console import ExitRequest, GoMain  # noqa: E402
from cli.menus import main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402

BANNER = r"""
  +------------------------------------------------------+
  |        LIBRARY MANAGEMENT SYSTEM  (Command Line)      |
  +------------------------------------------------------+
"""


def start_up():
    print(BANNER)
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode: {mode}")
    if not init_database(verbose=True):
        print("Warning: the database could not be initialised. Database features are unavailable.")
    backup_service.start_periodic_backup()
    log_system_event("startup", "library management system started")


def run():
    start_up()
    try:
        while True:
            try:
                main_menu()
            except GoMain:
                continue
            except ExitRequest:
                break
    except (EOFError, KeyboardInterrupt):
        print("\nInput closed. Exiting.")
    finally:
        backup_service.stop_periodic_backup()
        db_manager.reset_pool()
        log_system_event("shutdown", "library management system stopped")
    print("Thank you for using the Library Management System. Goodbye!")


if __name__ == "__main__":
    run()
