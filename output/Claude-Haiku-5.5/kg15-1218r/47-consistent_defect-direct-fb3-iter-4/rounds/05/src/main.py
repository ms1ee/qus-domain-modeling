"""Entry point for the Library Management System."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.settings import AUTO_BACKUP_INTERVAL_SECONDS  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from utils.database import init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from ui.menus import main_menu  # noqa: E402


def main():
    log_system_event("startup", "Library Management System starting")
    try:
        db_mode_manager.select_database_mode(prefer_sqlite=True)
        init_database(verbose=True)
    except Exception as exc:  # the program must keep running
        log_error("startup", repr(exc))
        print("Warning: database initialization failed. See logs/system.log for details.")

    backup_service.start_auto_backup(AUTO_BACKUP_INTERVAL_SECONDS)
    print("\nWelcome to the Library Management System!")
    try:
        main_menu()
    except (KeyboardInterrupt, EOFError):
        print("\nInput closed. Exiting.")
    except Exception as exc:
        log_error("main loop", repr(exc))
        print("An unexpected error occurred. The system will exit safely.")
    finally:
        backup_service.stop_auto_backup()
        log_system_event("shutdown", "Library Management System stopped")
    print("Goodbye!")


if __name__ == "__main__":
    main()
