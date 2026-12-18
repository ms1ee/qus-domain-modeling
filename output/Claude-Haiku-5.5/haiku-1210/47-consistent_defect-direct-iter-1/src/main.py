"""Entry point for the Library Management System."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.console import ExitProgram  # noqa: E402
from cli.menus import run_application  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from services.book_service import book_service  # noqa: E402
from utils.database import init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main():
    print("Starting Library Management System...")
    try:
        mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    except Exception as exc:  # defensive: never crash on startup
        print(f"Database initialization failed: {exc}")
        return 1
    if mode is None or not init_database():
        print("The database is not available. Check the configuration in config/database.py.")
        return 1

    if book_service.sync_inventory():
        print("Inventory counters verified.")
    backup_service.start_auto_backup()
    log_system_event("startup", f"system started with database mode '{mode}'")

    try:
        run_application()
    except (ExitProgram, KeyboardInterrupt):
        pass
    finally:
        backup_service.stop_auto_backup()
        log_system_event("shutdown", "system stopped")
        print("Goodbye.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
