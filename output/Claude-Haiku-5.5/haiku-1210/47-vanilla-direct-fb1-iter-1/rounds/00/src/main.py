"""Entry point for the Library Management System command-line application.

Run from the project root (the parent of src/):  python src/main.py
"""
from cli.main_menu import run_main_menu
from config.database_mode import db_mode_manager
from config.settings import APP_NAME, APP_VERSION, BACKUP_INTERVAL_HOURS, ensure_directories
from services.backup_service import backup_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_system_event


def print_banner():
    print("=" * 64)
    print(f" {APP_NAME} v{APP_VERSION}")
    print("=" * 64)


def report_database_status():
    """Print connection status and the structure of the core tables."""
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode : {mode}")
    print(f"Database file : {db_manager.db_path}")
    if not db_manager.test_connection():
        print("Database connection: FAILED. Check the database path and file permissions.")
        return False
    print("Database connection: OK")
    try:
        tables = db_manager.describe_tables()
    except DatabaseError as exc:
        print(f"Could not read table structure: {exc}")
        return False
    for name, columns in tables.items():
        print(f"Table '{name}':")
        if not columns:
            print("    (table missing)")
        for column in columns:
            flag = " PRIMARY KEY" if column["pk"] else ""
            print(f"    {column['name']:<14} {(column['type'] or 'TEXT'):<12}{flag}")
    return True


def main():
    ensure_directories()
    print_banner()
    report_database_status()
    backup_service.start_periodic_backup(BACKUP_INTERVAL_HOURS)
    log_system_event("STARTUP", f"{APP_NAME} v{APP_VERSION} started")
    try:
        run_main_menu()
    except (KeyboardInterrupt, EOFError):
        print("\nInterrupted. Shutting down...")
    finally:
        backup_service.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "System stopped")
        print("Goodbye!")


if __name__ == "__main__":
    main()
