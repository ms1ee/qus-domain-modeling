"""Entry point for the Library Management System."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.common import QuitProgram  # noqa: E402
from cli.main_menu import run_main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import db_manager  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main():
    print("=" * 60)
    print(" LIBRARY MANAGEMENT SYSTEM")
    print("=" * 60)
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    if mode is None:
        print("Could not initialise the database. See the messages above and logs/system.log.")
        return 1
    backup_service.start_periodic_backup()
    try:
        run_main_menu()
    except QuitProgram:
        pass
    except KeyboardInterrupt:
        print("\nInterrupted by user.")
    finally:
        backup_service.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "System stopped")
    print("Thank you for using the Library Management System. Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
