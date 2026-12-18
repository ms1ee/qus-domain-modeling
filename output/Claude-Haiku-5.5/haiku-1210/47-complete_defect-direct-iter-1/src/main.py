"""Entry point for the Library Management System (run: python src/main.py)."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.menus import LibraryCLI  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main():
    if sys.version_info < (3, 10):
        print("Python 3.10 or newer is required.")
        return 1
    print("Library Management System starting...")
    try:
        init_database()
    except Exception as exc:  # report and continue; the program must not crash
        print(f"Database initialization problem: {exc}")
    backup_service.start_periodic_backup()
    log_system_event("STARTUP", "Library Management System started")
    try:
        LibraryCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nInput closed. Exiting.")
    finally:
        backup_service.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "Library Management System stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
