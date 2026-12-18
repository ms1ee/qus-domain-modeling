"""Entry point of the Library Management System.

Run with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.console import print_error, print_info  # noqa: E402
from cli.main_menu import show_main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from services.auth_service import auth_service  # noqa: E402
from services.data_service import data_service  # noqa: E402
from services.user_service import user_service  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main():
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    if not init_database():
        print_error("Database initialization failed. See logs/system.log for details.")
        return 1
    if user_service.ensure_default_admin():
        print_info("Default administrator created: ID 'admin', password 'admin123'. "
                   "Please change this password after the first login.")
    data_service.start_periodic_backup()
    log_system_event("startup", f"database={db_manager.db_path}")
    try:
        show_main_menu()
    except (KeyboardInterrupt, EOFError):
        print()
    finally:
        auth_service.logout()
        backup_path = data_service.backup_database()
        if backup_path:
            print_info(f"Shutdown backup saved to {backup_path}")
        db_manager.close_all()
    print("Thank you for using the Library Management System. Goodbye!")
    log_system_event("shutdown", "normal")
    return 0


if __name__ == "__main__":
    sys.exit(main())
