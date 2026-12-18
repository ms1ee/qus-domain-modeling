"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
"""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)


def main() -> int:
    from config.settings import ensure_directories
    from services.backup_service import backup_service
    from ui.main_menu import run_main_menu
    from utils.database import db_manager, init_database
    from utils.logger import log_system_event

    ensure_directories()
    print("=" * 60)
    print("  LIBRARY MANAGEMENT SYSTEM")
    print("=" * 60)
    if not init_database():
        print("Database initialisation failed. Please check the configuration and try again.")
        return 1
    backup_service.start_auto_backup()
    log_system_event("startup", "library management system started")
    print("\nDefault administrator: student ID 'admin' (change its password after first login).")
    try:
        run_main_menu()
    except (KeyboardInterrupt, EOFError):
        print("\nInterrupted.")
    finally:
        backup_service.stop_auto_backup()
        db_manager.close_all()
        log_system_event("shutdown", "library management system stopped")
    print("Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
