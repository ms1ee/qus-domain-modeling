"""Entry point for the Library Management System."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.console import ExitRequested  # noqa: E402
from cli.menus import main_menu, print_startup_report  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import BACKUP_INTERVAL_SECONDS  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import db_manager  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main() -> None:
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    print_startup_report()
    backup_service.start_periodic_backup(BACKUP_INTERVAL_SECONDS)
    log_system_event("startup", "Library management system started")
    try:
        main_menu()
    except (ExitRequested, KeyboardInterrupt):
        pass
    finally:
        backup_service.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("shutdown", "Library management system stopped")
        print("\nThank you for using the Library Management System. Goodbye!")


if __name__ == "__main__":
    main()
