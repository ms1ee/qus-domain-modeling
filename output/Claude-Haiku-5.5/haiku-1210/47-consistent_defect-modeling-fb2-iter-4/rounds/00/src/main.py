"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.main_menu import run_main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import AUTO_BACKUP_INTERVAL_SECONDS, ensure_directories  # noqa: E402
from utils.backup import backup_manager  # noqa: E402
from utils.chart_generator import chart_generator  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def start_application():
    """Initialise storage and services, then run the main menu."""
    ensure_directories()
    print("Starting Library Management System...")
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode: {mode}")
    if not init_database(verbose=True):
        print("Error: the database is unavailable. Check config/settings.py and file permissions.")
        return 1

    chart_generator.cleanup_old_charts()
    backup_manager.start_periodic_backup(AUTO_BACKUP_INTERVAL_SECONDS)
    log_system_event("STARTUP", f"application started, database={db_manager.db_path}")

    try:
        run_main_menu()
    except (KeyboardInterrupt, EOFError):
        print("\nInput closed. Shutting down.")
    except Exception as exc:  # last line of defence: never show a traceback
        log_error("MAIN", repr(exc))
        print("An unexpected error occurred. The system shut down cleanly.")
    finally:
        backup_manager.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "application stopped")

    print("Library Management System closed.")
    return 0


if __name__ == "__main__":
    sys.exit(start_application())
