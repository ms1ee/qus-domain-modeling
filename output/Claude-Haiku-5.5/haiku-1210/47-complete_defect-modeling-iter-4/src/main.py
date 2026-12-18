"""Entry point of the Library Management System. Run with: python src/main.py"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from ui.console import print_error, print_header  # noqa: E402
from ui.main_menu import MainMenu  # noqa: E402
from utils.database import db_manager, describe_tables, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def report_database_status():
    """Report the connection status and table structures at startup."""
    print_header("DATABASE STATUS")
    connected = db_manager.test_connection()
    print(f"Connection: {'OK' if connected else 'FAILED'} -> {db_manager.db_path}")
    if not connected:
        print_error("Database is unavailable. Check the data directory and file permissions.")
    for table, columns in describe_tables().items():
        if not columns:
            print_error(f"Table '{table}' is not accessible.")
            continue
        print(f"Table '{table}':")
        for column in columns:
            key_mark = " PRIMARY KEY" if column["pk"] else ""
            print(f"    - {column['name']} ({column['type'] or 'UNTYPED'}){key_mark}")


def main():
    print("Starting Library Management System...")
    try:
        db_mode_manager.select_database_mode(prefer_sqlite=True)
        init_database()
        report_database_status()
        backup_service.start_auto_backup()
        MainMenu().run()
    except (KeyboardInterrupt, EOFError):
        print("\nInput closed. Exiting.")
    except Exception as exc:  # last-resort guard so the program ends cleanly
        log_error("main", repr(exc))
        print_error("An unexpected error occurred. See logs/system.log for details.")
    finally:
        backup_service.stop_auto_backup()
        db_manager.close_all()
        log_system_event("shutdown", "system stopped")
    print("Goodbye!")


if __name__ == "__main__":
    main()
