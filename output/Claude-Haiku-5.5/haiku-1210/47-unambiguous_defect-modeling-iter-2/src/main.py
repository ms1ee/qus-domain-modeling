"""Entry point for the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config import settings  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from services.auth_service import auth_service  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from ui.console import ExitRequested, LogoutRequested  # noqa: E402
from ui.menus import guest_menu  # noqa: E402
from utils.database import db_manager, report_database_status  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main() -> int:
    settings.ensure_directories()
    print(f"=== {settings.APP_NAME} v{settings.APP_VERSION} ===")
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    report_database_status()
    startup_backup = backup_service.create_backup()
    if startup_backup:
        print(f"Startup backup created: {startup_backup}")
    backup_service.start_auto_backup()
    log_system_event("startup", "Application started")
    try:
        while True:
            try:
                guest_menu()
            except LogoutRequested:
                continue
    except ExitRequested:
        print("Thank you for using the Library Management System. Goodbye!")
    except (EOFError, KeyboardInterrupt):
        print("\nInput closed. Exiting the system.")
    finally:
        auth_service.logout()
        backup_service.stop_auto_backup()
        db_manager.reset_pool()
        log_system_event("shutdown", "Application stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
