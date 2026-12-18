"""Entry point of the Library Management System.

Run with:  python main.py   (from the src directory, or from anywhere).
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.app import run_application  # noqa: E402
from cli.console import ExitRequested  # noqa: E402


def main():
    from config.database_mode import db_mode_manager
    from services.backup_service import backup_service
    from utils.database import init_database

    print("Library Management System - starting up")
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode: {mode}")
    if not init_database(verbose=True):
        print("Database initialisation failed. Check config/settings.py and file permissions. Exiting.")
        return 1

    backup_service.start_auto_backup()
    try:
        run_application()
    except (ExitRequested, KeyboardInterrupt):
        pass
    finally:
        backup_service.stop_auto_backup()
    print("Goodbye.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
