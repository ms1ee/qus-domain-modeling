"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
"""
from __future__ import annotations

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from services.auth_service import auth_service  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from ui.main_menu import run_application  # noqa: E402
from utils.database import init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main() -> int:
    print("Library Management System")
    print("-" * 64)
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode: {mode}")
    if not init_database(verbose=True):
        print("\nThe database is unavailable. Check the configuration and file permissions, then restart.")
        return 1

    backup_service.start_periodic_backup()
    log_system_event("STARTUP", "system started")
    try:
        run_application()
    except (KeyboardInterrupt, EOFError):
        print("\nInterrupted. Shutting down...")
    finally:
        backup_service.stop_periodic_backup()
        auth_service.logout()
        log_system_event("SHUTDOWN", "system stopped")
    print("Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
