"""Entry point for the Library Management System.

Run with:  python src/main.py   (or python main.py from inside src/)
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.settings import (  # noqa: E402
    DEFAULT_ADMIN_ID, DEFAULT_ADMIN_PASSWORD, ensure_directories,
)
from config.database_mode import db_mode_manager  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from services.user_service import user_service  # noqa: E402
from utils.database import db_manager  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402
from ui.console import (  # noqa: E402
    ExitProgram, print_error, print_header, print_info, print_ok,
)
from ui.main_menu import MainMenu  # noqa: E402


def _report_startup():
    """Report database connection status and table availability."""
    print_header("LIBRARY MANAGEMENT SYSTEM - STARTUP")
    mode = db_mode_manager.current_mode or db_mode_manager.select_database_mode(prefer_sqlite=True)
    if db_manager.test_connection():
        print_ok(f"Database connection established ({mode}): {db_manager.db_path}")
    else:
        print_error("Database connection FAILED. Check the database path and file permissions.")
    for table in ("user", "book", "user_book"):
        if db_manager.table_exists(table):
            print_ok(f"Table '{table}' is accessible ({len(db_manager.describe_table(table))} columns).")
        else:
            print_error(f"Table '{table}' is missing.")
    if user_service.ensure_default_admin():
        print_info(f"Default administrator created: {DEFAULT_ADMIN_ID} / {DEFAULT_ADMIN_PASSWORD}")
        print_info("Please change this password after your first login.")


def main():
    exit_code = 0
    try:
        ensure_directories()
        db_mode_manager.select_database_mode(prefer_sqlite=True)
        _report_startup()
        backup_service.start_periodic_backup()
        log_system_event("STARTUP", "Library Management System started")
        MainMenu().run()
    except ExitProgram:
        pass
    except KeyboardInterrupt:
        print_info("Interrupted by user.")
    except Exception as exc:  # last-resort guard: the program must not crash
        log_error("main", repr(exc))
        print_error("An unexpected error occurred. Details were written to the system log.")
        exit_code = 1
    finally:
        try:
            backup_service.stop_periodic_backup()
            backup_service.backup_database()
        except Exception as exc:
            log_error("shutdown_backup", repr(exc))
        db_manager.close_all()
        log_system_event("SHUTDOWN", "Library Management System stopped")
        print_info("Goodbye!")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
