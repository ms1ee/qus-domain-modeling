"""Entry point for the Library Management System. Run with: python src/main.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cli.main_menu import main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import APP_NAME, APP_VERSION, ensure_directories  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import db_manager, init_database, report_database_status  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main():
    ensure_directories()
    print(f"Starting {APP_NAME} v{APP_VERSION}")
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode: {mode}")
    init_database()
    report_database_status()
    backup_service.start_periodic_backup()
    log_system_event("STARTUP", f"{APP_NAME} v{APP_VERSION} started")
    try:
        main_menu()
    except (KeyboardInterrupt, EOFError):
        print("\nInterrupted. Shutting down safely.")
    finally:
        backup_service.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "system stopped")
    print("Goodbye!")


if __name__ == "__main__":
    main()
