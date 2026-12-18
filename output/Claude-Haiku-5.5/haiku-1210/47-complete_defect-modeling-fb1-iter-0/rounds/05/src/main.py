"""Program entry point. Run with: python src/main.py (from the project root or any directory)."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.console import print_banner  # noqa: E402
from cli.main_menu import main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main():
    print_banner("LIBRARY MANAGEMENT SYSTEM - STARTUP")
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode: {mode}")
    if not init_database():
        print("Warning: the database is not available. Data features will report errors.")
    backup_service.start_periodic_backup()
    log_system_event("STARTUP", f"system started (mode={mode})")
    try:
        main_menu()
    except (KeyboardInterrupt, EOFError):
        print("\nInput closed. Shutting down.")
    finally:
        backup_service.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "system stopped")
    print("Thank you for using the Library Management System. Goodbye!")


if __name__ == "__main__":
    main()
