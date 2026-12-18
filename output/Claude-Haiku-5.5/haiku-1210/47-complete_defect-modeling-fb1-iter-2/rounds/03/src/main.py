"""Entry point for the Library Management System.

Run from the project root with:  python src/main.py
"""
import sys

from config.database_mode import db_mode_manager
from config.settings import APP_NAME, APP_VERSION
from services.user_service import user_service
from ui.console import ExitApplication
from ui.menus import run_main_menu
from utils.backup import backup_manager
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_system_event


def startup_checks():
    """Report database status and make sure the default administrator exists."""
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode: {mode}")
    connected = db_manager.test_connection()
    if connected:
        print(f"Database connection: OK ({db_manager.db_path})")
    else:
        print("Database connection: FAILED. Check the database file and its permissions.")
        return False
    try:
        print("Table structure:")
        print(db_manager.describe_tables())
        if user_service.ensure_default_admin():
            print("Default administrator created: ID 'admin', password 'admin123'.")
            print("Please change this password after your first login.")
    except DatabaseError:
        print("Database error during initialisation. Some functions may be unavailable.")
        return False
    return True


def main():
    print(f"Starting {APP_NAME} v{APP_VERSION} ...")
    log_system_event("STARTUP", f"version={APP_VERSION}")
    exit_code = 0
    try:
        if startup_checks():
            backup_manager.start_periodic_backup()
        run_main_menu()
    except ExitApplication:
        pass
    except KeyboardInterrupt:
        print()
    except Exception as exc:
        log_error("MAIN", f"{type(exc).__name__}: {exc}")
        print("A fatal error occurred. Details were written to logs/system.log.")
        exit_code = 1
    finally:
        backup_manager.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "program exited")
    print("Thank you for using the Library Management System. Goodbye!")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
