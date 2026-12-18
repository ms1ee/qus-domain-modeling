"""Entry point for the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.console import print_error, print_header, print_info  # noqa: E402
from cli.main_menu import MainMenu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import APP_NAME, APP_VERSION  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from services.user_service import user_service  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main():
    print_header(f"{APP_NAME} v{APP_VERSION}")
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    if not init_database():
        print_error("The database could not be initialized. Check config/settings.py and file permissions.")
        return 1

    created, message = user_service.ensure_default_admin()
    if created:
        print_info(message)

    backup_service.start_auto_backup()
    log_system_event("startup", f"version={APP_VERSION} db={db_manager.db_path}")
    try:
        MainMenu().run()
    except KeyboardInterrupt:
        print("\nInterrupted by user.")
    finally:
        backup_service.stop_auto_backup()
        db_manager.close_all()
        log_system_event("shutdown", "normal shutdown")
    print("Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
