"""Entry point for the Library Management System."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.menus import run_main_menu  # noqa: E402
from cli.ui import ExitProgram, print_banner  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import APP_NAME, APP_VERSION  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main():
    """Initialise the database, start background services and show the main menu."""
    print_banner(f"{APP_NAME} v{APP_VERSION}")
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode: {mode}")
    if not init_database():
        print("[WARNING] The database is not fully available. Some functions may fail "
              "until the problem is fixed.")
    backup_service.start_periodic_backup()
    log_system_event("STARTUP", f"{APP_NAME} v{APP_VERSION} started")
    try:
        run_main_menu()
    except (ExitProgram, KeyboardInterrupt):
        print("\nSession interrupted.")
    finally:
        backup_service.stop_periodic_backup()
        log_system_event("SHUTDOWN", "system stopped")
    print("Thank you for using the Library Management System. Goodbye!")


if __name__ == "__main__":
    main()
