"""Entry point of the Library Management System."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.console import ExitApplication  # noqa: E402
from cli.main_menu import run_main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import ensure_directories  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main() -> None:
    ensure_directories()
    print("Library Management System is starting...")
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    init_database(verbose=True)
    backup_service.start_periodic_backup()
    log_system_event("START", "application started")
    try:
        run_main_menu()
    except (ExitApplication, KeyboardInterrupt):
        pass
    finally:
        backup_service.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("STOP", "application stopped")
    print("Goodbye!")


if __name__ == "__main__":
    main()
