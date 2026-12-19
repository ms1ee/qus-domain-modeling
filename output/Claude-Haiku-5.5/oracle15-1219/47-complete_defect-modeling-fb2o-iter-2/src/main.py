"""Entry point for the Library Management System.

Run with: python src/main.py
"""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.main_menu import run_main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import describe_database, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main() -> int:
    """Initialise the system, run the main menu and shut down cleanly."""
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode: {mode}")

    if not init_database():
        print("[WARNING] Database initialisation failed. Some functions may be unavailable.")
    describe_database()

    backup_service.start_periodic_backup()
    log_system_event("startup", f"Library system started (mode={mode})")

    try:
        run_main_menu()
    except (KeyboardInterrupt, EOFError):
        print("\nInterrupted. Exiting...")
    finally:
        backup_service.stop_periodic_backup()
        log_system_event("shutdown", "Library system stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
