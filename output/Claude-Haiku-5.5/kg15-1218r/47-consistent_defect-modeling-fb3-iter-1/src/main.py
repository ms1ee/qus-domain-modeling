"""Entry point: initialises the database and starts the command-line interface.

Run from the project root with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.main_menu import MainMenu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import ensure_directories  # noqa: E402
from utils.backup import backup_manager  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main() -> int:
    ensure_directories()
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print("=" * 64)
    print("LIBRARY MANAGEMENT SYSTEM".center(64))
    print("=" * 64)
    print(f"Database mode: {mode}")
    if not init_database():
        print("[WARNING] The database is not fully available. Some functions may fail; "
              "the program will keep running.")
    backup_manager.start_periodic_backup()
    log_system_event("startup", f"database_mode={mode}")
    try:
        MainMenu().run()
    except (KeyboardInterrupt, EOFError):
        print("\nInput closed. Shutting down...")
    finally:
        log_system_event("shutdown", "program exited")
        db_manager.close_all()
    print("Thank you for using the Library Management System. Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
