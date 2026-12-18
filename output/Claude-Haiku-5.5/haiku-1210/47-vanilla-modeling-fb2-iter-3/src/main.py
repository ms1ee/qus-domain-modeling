"""Entry point of the Library Management System."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.main_menu import run_main_menu  # noqa: E402
from cli.ui import print_error  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import BACKUP_INTERVAL_SECONDS  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def main() -> int:
    exit_code = 0
    try:
        db_mode_manager.select_database_mode(prefer_sqlite=True)
        if not init_database():
            print_error("Database is not available. Check the configuration and try again.")
            return 1
        backup_service.start_periodic_backup(BACKUP_INTERVAL_SECONDS)
        log_system_event("STARTUP", "Library management system started")
        run_main_menu()
    except (KeyboardInterrupt, EOFError):
        print("\nInterrupted. Exiting...")
    except Exception as exc:  # last-resort guard: never crash with a traceback
        log_error("MAIN", repr(exc))
        print_error("An unexpected error occurred. Details were written to logs/system.log.")
        exit_code = 1
    finally:
        log_system_event("SHUTDOWN", "Library management system stopped")
        db_manager.close_all()
    print("Goodbye!")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
