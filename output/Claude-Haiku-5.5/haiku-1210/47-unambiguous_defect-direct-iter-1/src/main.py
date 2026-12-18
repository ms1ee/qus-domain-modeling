"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cli.console import SessionExit, print_header  # noqa: E402
from cli.main_menu import MainMenu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import APP_NAME, APP_VERSION  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main():
    print_header(f"{APP_NAME} v{APP_VERSION}")
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    if not init_database(verbose=True):
        print("[Warning] Database initialization failed. Check logs/system.log. "
              "Some functions may be unavailable.")
    backup_service.start_periodic_backup()
    log_system_event("STARTUP", f"{APP_NAME} v{APP_VERSION} started")
    try:
        MainMenu().run()
    except (SessionExit, KeyboardInterrupt):
        pass
    finally:
        backup_service.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "System stopped")
        print("\nThank you for using the Library Management System. Goodbye!")


if __name__ == "__main__":
    main()
