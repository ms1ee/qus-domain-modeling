"""Entry point of the Library Management System.

Run with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.common import print_header, print_info, print_success  # noqa: E402
from cli.main_menu import run_main_menu, show_database_status  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import BUSINESS_RULES, ensure_directories  # noqa: E402
from utils.backup import backup_manager  # noqa: E402
from utils.database import DEFAULT_ADMIN_ID, DEFAULT_ADMIN_PASSWORD, db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main():
    ensure_directories()
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    print_header("LIBRARY MANAGEMENT SYSTEM")
    print_info("Initializing database...")
    initialized = init_database()
    show_database_status()
    if initialized:
        print_success("Database is ready.")
        print_info(f"Default administrator: {DEFAULT_ADMIN_ID} / {DEFAULT_ADMIN_PASSWORD} "
                   "(change this password after the first login).")
    else:
        print_info("[!] Database initialization failed. Check logs/system.log; the menus may be unavailable.")
    backup_manager.start_periodic_backup(BUSINESS_RULES["backup_interval_seconds"])
    log_system_event("startup", f"mode={db_mode_manager.current_mode}")
    try:
        run_main_menu()
    except (KeyboardInterrupt, EOFError):
        print("\nInterrupted. Shutting down safely.")
    finally:
        backup_manager.stop()
        db_manager.close_all()
        log_system_event("shutdown", "program exited")
    print("Goodbye!")


if __name__ == "__main__":
    main()
