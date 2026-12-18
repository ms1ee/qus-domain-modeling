"""Entry point for the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import ensure_directories  # noqa: E402
from ui.console import ExitProgram  # noqa: E402
from ui.menus import build_main_menu  # noqa: E402
from utils.backup import backup_manager  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main():
    ensure_directories()
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print("=" * 60)
    print("   Library Management System")
    print("=" * 60)
    print(f"Database mode: {mode}")
    if not init_database(verbose=True):
        print("WARNING: The database is not fully available. Some functions may fail.")

    backup_manager.start_periodic_backup()
    log_system_event("startup", f"database mode={mode}")
    try:
        build_main_menu().run()
    except (ExitProgram, EOFError, KeyboardInterrupt):
        print()
    finally:
        backup_manager.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("shutdown", "application stopped")
    print("Goodbye!")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nInterrupted. Goodbye!")
