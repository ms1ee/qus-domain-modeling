"""Entry point of the Library Management System.

Run from the project root:  python src/main.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cli.io_utils import ExitRequested  # noqa: E402
from cli.main_menu import MainMenu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import ensure_directories  # noqa: E402
from utils.backup import backup_manager  # noqa: E402
from utils.database import db_manager  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def main():
    ensure_directories()
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    print("=" * 60)
    print(" Library Management System")
    print(f" Database: SQLite ({db_manager.db_path})")
    print("=" * 60)
    backup_manager.start_auto_backup()
    log_system_event("STARTUP", "system started")
    try:
        MainMenu().run()
    except ExitRequested:
        pass
    except Exception as exc:  # never crash with a traceback
        log_error("MAIN", repr(exc))
        print("An unexpected error occurred. The system is shutting down safely.")
    finally:
        backup_manager.stop_auto_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "system stopped")
        print("Goodbye!")


if __name__ == "__main__":
    main()
