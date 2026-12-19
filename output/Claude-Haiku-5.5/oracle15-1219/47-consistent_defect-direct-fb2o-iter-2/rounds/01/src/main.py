"""Entry point for the Library Management System (run: python src/main.py)."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import ensure_directories  # noqa: E402
from cli.console import ExitRequested, print_error, print_title  # noqa: E402
from cli.main_menu import run_main_menu  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from services.user_service import user_service  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def main():
    print_title("LIBRARY MANAGEMENT SYSTEM")
    try:
        ensure_directories()
    except OSError as exc:
        print_error(f"Cannot create output directories: {exc.strerror or 'unknown error'}")

    db_mode_manager.select_database_mode(prefer_sqlite=True)
    if not init_database():
        print_error("Database initialization reported problems. Check config/settings.py and permissions.")

    user_service.ensure_default_admin()
    backup_service.start_periodic_backup()
    log_system_event("startup", f"Library system started, database={db_manager.db_path}")

    exit_code = 0
    try:
        run_main_menu()
    except ExitRequested:
        pass
    except KeyboardInterrupt:
        print()
    except Exception as exc:  # the program must not crash on unexpected errors
        log_error("main", repr(exc))
        print_error("An unexpected error occurred. Details were written to logs/system.log.")
        exit_code = 1
    finally:
        backup_service.stop_periodic_backup()
        db_manager.reset_pool()
        log_system_event("shutdown", "Library system stopped")

    print("\nThank you for using the Library Management System. Goodbye!")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
