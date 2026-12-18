"""Entry point for the Library Management System.

Run from the project root with: python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402
from ui.main_menu import MainMenu  # noqa: E402


def main():
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    init_database()
    backup_service.start_periodic_backup()
    log_system_event("startup", "Library Management System started")
    try:
        MainMenu().run()
    except (KeyboardInterrupt, EOFError):
        print("\nInput closed. Shutting down...")
    except Exception as exc:  # last-resort guard so the program never crashes silently
        log_system_event("crash", f"unexpected error: {exc}")
        print(f"An unexpected error occurred: {exc}. The system will shut down safely.")
    finally:
        backup_service.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("shutdown", "Library Management System stopped")
    print("Thank you for using the Library Management System. Goodbye!")


if __name__ == "__main__":
    main()
