"""Entry point of the Library Management System.

Run with:  python src/main.py   (from the project root)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cli.menus import run_main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import APP_NAME, APP_VERSION, ensure_directories  # noqa: E402
from services.data_service import auto_backup_scheduler  # noqa: E402
from utils.database import db_manager, describe_tables, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402
from cli.console import print_title  # noqa: E402


def startup():
    """Select the database, report its status and show the table structure."""
    ensure_directories()
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print_title(f"{APP_NAME} v{APP_VERSION}")
    print(f"Database mode : {mode}")
    print(f"Database file : {db_manager.db_path}")
    if db_manager.test_connection() and init_database():
        print("Database connection: OK")
        try:
            for table, columns in describe_tables().items():
                names = ", ".join(f"{c['name']} ({c['type']})" for c in columns)
                print(f"  Table '{table}': {names}")
        except Exception as exc:
            log_error("describe_tables", str(exc))
            print(f"  Table structure unavailable: {exc}")
    else:
        print("Database connection: FAILED. Check the database file and directory permissions.")
        print("The menus will still open, but database features will report errors.")
    log_system_event("STARTUP", f"{APP_NAME} v{APP_VERSION} started")


def main():
    try:
        startup()
        auto_backup_scheduler.start()
        run_main_menu()
    except (KeyboardInterrupt, EOFError):
        print("\nInterrupted. Exiting.")
    except Exception as exc:
        log_error("main", repr(exc))
        print(f"A fatal error occurred: {exc}. See logs/system.log for details.")
    finally:
        auto_backup_scheduler.stop()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "Library system stopped")
    print("Goodbye!")


if __name__ == "__main__":
    main()
