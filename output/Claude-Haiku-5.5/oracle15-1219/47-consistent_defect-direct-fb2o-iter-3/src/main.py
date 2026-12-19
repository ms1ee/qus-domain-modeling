"""Entry point for the Library Management System.

Run with:  python src/main.py   (or python main.py from inside src/)
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli import app  # noqa: E402
from cli.menu import ExitRequested  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import ensure_directories  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main() -> int:
    ensure_directories()
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode: {mode}")
    if init_database(verbose=True):
        print("Database initialisation complete.")
    else:
        print("WARNING: the database is unavailable. Data operations will report errors.")
    backup_service.start_auto_backup()
    log_system_event("startup", f"mode={mode}")
    try:
        app.run()
    except (ExitRequested, KeyboardInterrupt):
        print()
    finally:
        log_system_event("shutdown", "program exited")
        print("Thank you for using the Library Management System. Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
