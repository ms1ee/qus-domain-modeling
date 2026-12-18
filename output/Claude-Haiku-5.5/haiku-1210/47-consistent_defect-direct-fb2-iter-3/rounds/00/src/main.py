"""Entry point for the Library Management System (command-line application)."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.settings import ensure_directories  # noqa: E402

ensure_directories()

from cli.console import ExitApplication  # noqa: E402
from cli.menus import main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from services.auth_service import auth_service  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402

BANNER = r"""
  ==============================================================
            LIBRARY MANAGEMENT SYSTEM  -  Command Line Edition
  ==============================================================
"""


def main():
    """Start the application: report database status, start backups, show the main menu."""
    print(BANNER)
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode: {mode}")
    database_ready = init_database(verbose=True)
    if database_ready:
        backup_service.start_periodic_backup()
    else:
        print("Warning: the database is not ready. Database functions may be unavailable.")
    log_system_event("startup", f"application started; database_ready={database_ready}")

    try:
        main_menu()
    except ExitApplication:
        pass
    except KeyboardInterrupt:
        print("\nInterrupted by user.")
    finally:
        auth_service.logout()
        backup_service.stop_periodic_backup()

    log_system_event("shutdown", "application stopped")
    print("Thank you for using the Library Management System. Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
