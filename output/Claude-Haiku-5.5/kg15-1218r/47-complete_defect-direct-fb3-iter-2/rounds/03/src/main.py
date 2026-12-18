"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
"""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import APP_NAME, APP_VERSION  # noqa: E402
from services.backup_service import backup_scheduler  # noqa: E402
from ui.main_menu import run_main_menu  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main():
    print("=" * 64)
    print(f" {APP_NAME} v{APP_VERSION}")
    print("=" * 64)
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(db_mode_manager.last_message)
    if not init_database(verbose=True):
        print("Database initialization failed. Some features may be unavailable; check logs/system.log.")
    backup_scheduler.start()
    log_system_event("STARTUP", f"{APP_NAME} v{APP_VERSION} started")
    try:
        run_main_menu()
    except (KeyboardInterrupt, EOFError):
        print("\nInput ended. Shutting down.")
    finally:
        backup_scheduler.stop()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "system stopped")
    print("Thank you for using the Library Management System. Goodbye!")


if __name__ == "__main__":
    main()
