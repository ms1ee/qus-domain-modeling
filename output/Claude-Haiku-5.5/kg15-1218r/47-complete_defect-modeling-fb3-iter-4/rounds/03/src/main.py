"""Entry point for the Library Management System."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)


def main():
    from cli.input_utils import ExitRequested
    from cli.main_menu import run_main_menu
    from config.database_mode import db_mode_manager
    from services.backup_service import backup_service
    from utils.database import db_manager, init_database
    from utils.logger import log_system_event

    print("=" * 60)
    print("  LIBRARY MANAGEMENT SYSTEM")
    print("=" * 60)
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    if init_database(verbose=True):
        print("[DB] Database is ready.")
    else:
        print("[DB] Database is not available. Some functions may fail; see logs/system.log.")

    backup_service.start_periodic_backup()
    log_system_event("startup", "system started")
    try:
        run_main_menu()
    except (ExitRequested, KeyboardInterrupt):
        print("\nInterrupted.")
    finally:
        backup_service.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("shutdown", "system stopped")
    print("Thank you for using the Library Management System. Goodbye!")


if __name__ == "__main__":
    main()
