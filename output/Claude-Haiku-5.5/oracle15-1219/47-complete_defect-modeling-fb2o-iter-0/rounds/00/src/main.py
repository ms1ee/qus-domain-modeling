"""Entry point of the Library Management System."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from services.backup_service import auto_backup_scheduler  # noqa: E402
from ui.console import ExitProgram  # noqa: E402
from ui.main_menu import run_main_menu  # noqa: E402
from utils.database import init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main():
    print("=" * 60)
    print(" LIBRARY MANAGEMENT SYSTEM")
    print("=" * 60)
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Selected database mode: {mode}")
    if not init_database(verbose=True):
        print("Warning: the database is not fully available. Some functions may not work.")
    auto_backup_scheduler.start()
    log_system_event("startup", "library management system started")
    try:
        run_main_menu()
    except (ExitProgram, KeyboardInterrupt):
        print("\nSession interrupted.")
    finally:
        auto_backup_scheduler.stop()
        log_system_event("shutdown", "library management system stopped")
        print("Thank you for using the Library Management System. Goodbye!")


if __name__ == "__main__":
    main()
