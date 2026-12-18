"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.console import QuitProgram, print_header  # noqa: E402
from cli.main_menu import run_main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import ensure_output_dirs  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def check_database():
    """Select the database mode, verify the connection and report the table structure."""
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode : {mode}")
    print(f"Database file : {db_manager.db_path}")
    if not db_manager.test_connection():
        print("Database connection: FAILED. Check the file path and permissions.")
        return False
    print("Database connection: OK")
    if not init_database():
        return False
    try:
        print("Table structure:")
        for line in db_manager.describe_tables():
            print("  " + line)
    except Exception as exc:  # report but keep running
        log_error("STARTUP", f"cannot describe tables: {exc}")
        print("  Could not read table structure; see the system log.")
        return False
    return True


def main():
    print_header("LIBRARY MANAGEMENT SYSTEM")
    ensure_output_dirs()
    log_system_event("STARTUP", "Library management system starting")
    try:
        database_ok = check_database()
        if not database_ok:
            print("Warning: the database is unavailable. Database operations will report errors.")
        backup_service.start_periodic_backup()
        run_main_menu()
    except QuitProgram:
        pass
    except KeyboardInterrupt:
        print()
    except Exception as exc:  # last-resort guard so the program ends gracefully
        log_error("MAIN", f"fatal error: {exc}")
        print("A fatal error occurred. Details were written to logs/system.log.")
    finally:
        backup_service.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "Library management system stopped")
        print("Goodbye!")


if __name__ == "__main__":
    main()
