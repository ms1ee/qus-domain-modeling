"""Entry point for the Library Management System (run with: python src/main.py)."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.console import ExitProgram, print_header  # noqa: E402
from cli.menus import run_main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import AUTO_BACKUP_INTERVAL_HOURS  # noqa: E402
from services.data_service import data_service  # noqa: E402
from utils.database import DatabaseError, TABLE_NAMES, db_manager, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def report_startup_status():
    """Report database connection status and table structures at startup."""
    print_header("LIBRARY MANAGEMENT SYSTEM - STARTUP CHECK")
    print(f"Database mode : {db_mode_manager.current_mode}")
    print(f"Database file : {db_manager.db_path}")
    if db_manager.test_connection():
        print("Connection    : OK")
    else:
        print("Connection    : FAILED (check the database file and its permissions)")
    for table in TABLE_NAMES:
        try:
            count = db_manager.execute_query(f"SELECT COUNT(*) AS c FROM {table}")[0]["c"]
            print(f"Table '{table}': accessible, {count} record(s)")
            for column in db_manager.table_info(table):
                pk_flag = " PRIMARY KEY" if column.get("pk") else ""
                print(f"    {column['name']:<16} {column['type']}{pk_flag}")
        except DatabaseError as exc:
            print(f"Table '{table}': NOT accessible ({exc})")


def main():
    """Initialise the system and run the interactive main menu."""
    exit_code = 0
    try:
        db_mode_manager.select_database_mode(prefer_sqlite=True)
        if not init_database():
            print("Database initialization failed. Check the log for details.")
            return 1
        report_startup_status()
        data_service.start_auto_backup(AUTO_BACKUP_INTERVAL_HOURS)
        log_system_event("startup", "system started")
        print("\nWelcome to the Library Management System. Type h at any menu for help.")
        run_main_menu()
    except ExitProgram:
        pass
    except KeyboardInterrupt:
        print()
    except Exception as exc:  # last-resort guard so the program never crashes
        log_error("main", f"{type(exc).__name__}: {exc}")
        print("An unexpected error occurred. Details were written to logs/system.log.")
        exit_code = 1
    print("Goodbye!")
    log_system_event("shutdown", "system stopped")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
