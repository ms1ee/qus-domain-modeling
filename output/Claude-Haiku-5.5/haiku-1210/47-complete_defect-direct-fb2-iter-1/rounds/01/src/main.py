"""Entry point for the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.settings import ensure_directories  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from utils.database import db_manager, TABLE_NAMES  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from cli.main_menu import run_main_menu  # noqa: E402


def print_table_structures():
    """Display the column layout of the user, book and loan tables."""
    print("\nTable structures:")
    for table in TABLE_NAMES:
        try:
            columns = db_manager.get_table_structure(table)
        except Exception as exc:  # noqa: BLE001 - report and continue
            print(f"  {table}: unavailable ({exc})")
            continue
        print(f"  [{table}] {len(columns)} column(s)")
        for col in columns:
            flags = []
            if col.get("pk"):
                flags.append("PK")
            if col.get("notnull"):
                flags.append("NOT NULL")
            print(f"     - {col.get('name'):<16} {str(col.get('type') or ''):<14} {' '.join(flags)}")


def main():
    print("Starting Library Management System...")
    ensure_directories()

    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode: {mode or 'UNAVAILABLE'}")

    if not db_manager.test_connection():
        print("Database connection FAILED. Check the database path and permissions in config/settings.py.")
        print("The program cannot continue.")
        return 1

    print("Database connection: OK")
    print(f"Database file: {db_manager.db_path}")
    print_table_structures()
    print("Default administrator account: admin / admin123 (please change the password after first login)")

    backup_service.start_auto_backup()
    exit_code = 0
    try:
        run_main_menu()
    except (KeyboardInterrupt, EOFError):
        print("\nInterrupted by user.")
    except Exception as exc:  # noqa: BLE001 - keep the program from crashing
        log_error("main", repr(exc))
        print("An unexpected error occurred. Shutting down safely.")
        exit_code = 1
    finally:
        backup_service.stop_auto_backup()
        backup_service.create_backup()
        db_manager.close_all()
        log_system_event("shutdown", "system stopped")

    print("Goodbye!")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
