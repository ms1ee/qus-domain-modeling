"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.main_menu import MainMenu  # noqa: E402
from cli.menu_utils import ExitRequested  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import APP_VERSION  # noqa: E402
from services.auth_service import auth_service  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def main():
    print(f"Library Management System v{APP_VERSION}")
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    if not init_database():
        print("\nWarning: database initialization reported problems. Some functions may be unavailable.")
    backup_service.start_periodic_backup()
    log_system_event("STARTUP", f"library system v{APP_VERSION} started")
    exit_code = 0
    try:
        MainMenu().run()
    except (KeyboardInterrupt, ExitRequested):
        print("\nInterrupted. Exiting the system.")
    except Exception as exc:  # Last-resort guard so the program ends gracefully.
        log_error("main", repr(exc))
        print("A fatal error occurred. Details were written to logs/system.log.")
        exit_code = 1
    finally:
        auth_service.logout()
        backup_service.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "library system stopped")
    print("Goodbye!")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
