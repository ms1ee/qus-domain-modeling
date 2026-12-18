"""Entry point of the Library Management System.

Run from the project root:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)


def _print_database_report(db_manager) -> None:
    print("Database structure:")
    try:
        for table, columns in db_manager.describe_tables().items():
            print(f"  Table '{table}':")
            for column in columns:
                pk = " PRIMARY KEY" if column.get("pk") else ""
                print(f"    - {column['name']} {column.get('type') or ''}{pk}")
    except Exception as exc:
        print(f"  Could not read table structure: {exc}")


def main() -> int:
    from config.database_mode import db_mode_manager
    from config.settings import APP_NAME, DB_FILE, ensure_directories
    from services.data_service import auto_backup
    from ui.console import InputAborted, print_header
    from ui.main_menu import run_main_menu
    from utils.database import db_manager
    from utils.logger import log_system_event

    ensure_directories()
    print_header(APP_NAME)

    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode   : {mode}")
    connected = db_manager.test_connection()
    print(f"Database status : {'connected' if connected else 'FAILED'} ({db_manager.db_path or DB_FILE})")
    if connected:
        _print_database_report(db_manager)
    else:
        print("Warning: the database is unavailable. Check the settings in config/settings.py.")
        print("Some features will not work until the database is accessible.")

    auto_backup.start()
    log_system_event("STARTUP", f"{APP_NAME} started; database {'connected' if connected else 'unavailable'}")

    try:
        run_main_menu()
    except InputAborted:
        print("\nInput closed. Exiting.")
    except KeyboardInterrupt:
        print()
    finally:
        auto_backup.stop()
        if auth_logged_in():
            from services.auth_service import auth_service
            auth_service.logout()
        log_system_event("SHUTDOWN", "system stopped")
        db_manager.close_all()
    print("Goodbye!")
    return 0


def auth_logged_in() -> bool:
    from services.auth_service import auth_service
    return auth_service.is_logged_in()


if __name__ == "__main__":
    sys.exit(main())
