"""Entry point for the Library Management System.

Run from the project root with:  python src/main.py
"""
from config.database_mode import db_mode_manager
from config.settings import ensure_directories
from services.auth_service import auth_service
from services.backup_service import backup_service
from utils.database import db_manager
from utils.logger import log_system_event
from ui.main_menu import main_menu


def print_startup_status():
    print("=" * 60)
    print(" Library Management System")
    print("=" * 60)
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode : {mode}")
    print(f"Database file : {db_manager.db_path}")
    if db_manager.test_connection():
        print("Connection    : OK")
    else:
        print("Connection    : FAILED - check the database file path and permissions.")
    for table, ok in db_manager.check_tables().items():
        print(f"Table {table:<10}: {'accessible' if ok else 'NOT accessible'}")
        if ok:
            columns = ", ".join(col["name"] for col in db_manager.describe_table(table))
            print(f"                 columns: {columns}")


def main():
    try:
        ensure_directories()
    except OSError as exc:
        print(f"Warning: could not create output directories: {exc}")
    log_system_event("startup", "library management system started")
    print_startup_status()
    backup_service.start_periodic_backup()
    try:
        main_menu()
    except (KeyboardInterrupt, EOFError):
        print("\nInterrupted. Exiting.")
    finally:
        auth_service.logout()
        log_system_event("shutdown", "library management system stopped")
        db_manager.close_all()
        print("Goodbye.")


if __name__ == "__main__":
    main()
