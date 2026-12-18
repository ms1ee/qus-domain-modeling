"""Entry point of the Library Management System.

Run with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.console import QuitProgram, print_header  # noqa: E402
from cli.main_menu import build_main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import ensure_directories  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import db_manager, get_table_structure, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def startup():
    """Report database status, verify the tables and start background services."""
    ensure_directories()
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print_header("Library Management System - Startup Check")
    print(f"  Database mode : {mode}")
    print(f"  Database file : {db_manager.db_path}")
    connected = db_manager.test_connection()
    print(f"  Connection    : {'OK' if connected else 'FAILED'}")
    initialised = init_database()
    if initialised:
        print("  Tables        : user, book and user_book are accessible")
        for table, columns in get_table_structure().items():
            print(f"    Table `{table}`:")
            for column in columns:
                print(f"       - {column['name']} {column['type']}")
        backup_service.backup_database()
    else:
        print("  Warning       : database tables could not be initialised; some features may fail.")
    backup_service.start_auto_backup()
    log_system_event("STARTUP", f"System started; database connection {'OK' if connected else 'FAILED'}")


def main():
    try:
        startup()
    except Exception as exc:  # the program must keep running even if the startup check fails
        log_error("STARTUP", str(exc))
        print(f"Startup check reported an error: {exc}")
    try:
        build_main_menu().run()
    except (QuitProgram, KeyboardInterrupt):
        pass
    finally:
        backup_service.stop_auto_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "System stopped")
    print("\nThank you for using the Library Management System. Goodbye!")


if __name__ == "__main__":
    main()
