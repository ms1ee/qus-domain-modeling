"""Entry point for the Library Management System.

Run from the project root with:  python src/main.py
"""
import sys

from config.database_mode import db_mode_manager
from config.settings import BACKUP_INTERVAL_HOURS
from services.backup_service import backup_service
from ui.console import ExitProgram
from ui.menus import main_menu
from utils.database import TABLE_NAMES, db_manager, describe_schema
from utils.logger import log_system_event


def report_database_status():
    """Report connection status and confirm the core tables are accessible."""
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode     : {mode}")
    print(f"Database file     : {db_manager.db_path}")
    if db_manager.test_connection():
        print("Connection status : OK")
    else:
        print("Connection status : FAILED - check file permissions and the data directory.")
    for table in TABLE_NAMES:
        rows = db_manager.execute_query(f"SELECT COUNT(*) AS total FROM {table}")
        if rows:
            print(f"Table '{table}': accessible ({rows[0]['total']} rows)")
        else:
            print(f"Table '{table}': NOT accessible")
    for table, columns in describe_schema().items():
        details = ", ".join(f"{column['name']} {column['type']}" for column in columns)
        print(f"  {table}: {details}")


def main():
    print("=" * 60)
    print(" Library Management System")
    print("=" * 60)
    report_database_status()
    backup_service.start_periodic_backup(BACKUP_INTERVAL_HOURS)
    log_system_event("startup", "library management system started")
    try:
        main_menu()
    except (ExitProgram, KeyboardInterrupt):
        print()
    finally:
        backup_service.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("shutdown", "library management system stopped")
    print("Thank you for using the Library Management System. Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
