"""Entry point of the Library Management System (run: python main.py from the src directory)."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import sqlite3  # noqa: E402

from cli.console import ExitRequested  # noqa: E402
from cli.main_menu import run_main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from services.auth_service import auth_service  # noqa: E402
from services.backup_service import auto_backup_scheduler  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def report_startup():
    """Print database connection status and table structure."""
    print("=" * 60)
    print(" Library Management System - starting up")
    print("=" * 60)
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode    : {mode} (SQLite)")
    print(f"Database file    : {db_manager.db_path}")
    init_database(create_default_admin=True)
    if db_manager.test_connection():
        print("Connection status: CONNECTED")
    else:
        print("Connection status: FAILED - check the data directory and file permissions.")
    try:
        for table, columns in db_manager.describe_tables().items():
            print(f"Table '{table}':")
            for column in columns:
                flag = " (PK)" if column["pk"] else ""
                print(f"    {column['name']:<14} {column['type'] or '-':<14}{flag}")
    except sqlite3.Error as exc:
        log_error("STARTUP", str(exc))
        print("Could not read table structure. The system will continue with limited information.")
    print("=" * 60)


def main():
    exit_code = 0
    try:
        report_startup()
        auto_backup_scheduler.start()
        log_system_event("STARTUP", "Library Management System started")
        run_main_menu()
    except ExitRequested:
        pass
    except KeyboardInterrupt:
        print()
    except Exception as exc:  # Keep errors friendly; never show internal details.
        log_error("MAIN", repr(exc))
        print("A fatal error occurred. Please check logs/system.log for details.")
        exit_code = 1
    finally:
        auto_backup_scheduler.stop()
        auth_service.logout()
        log_system_event("SHUTDOWN", "Library Management System stopped")
        print("Goodbye!")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
