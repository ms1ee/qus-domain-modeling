"""Entry point of the Library Management System (run: python main.py)."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import ensure_directories  # noqa: E402
from ui.menu import ExitProgram  # noqa: E402
from ui.screens import build_main_menu  # noqa: E402
from utils.backup import backup_manager  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def main():
    print("=" * 64)
    print(" LIBRARY MANAGEMENT SYSTEM")
    print("=" * 64)
    ensure_directories()
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"[DB] Database mode: {mode}")
    if not init_database(verbose=True):
        print("[DB] WARNING: database initialization failed. Some functions may be unavailable.")
        log_error("STARTUP", "database initialization failed")
    backup_manager.start_periodic_backup()
    log_system_event("STARTUP", "Library Management System started")
    try:
        build_main_menu().run()
    except ExitProgram:
        pass
    except (KeyboardInterrupt, EOFError):
        print("\nInput closed. Shutting down.")
    finally:
        backup_manager.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "Library Management System stopped")
    print("Goodbye!")


if __name__ == "__main__":
    main()
