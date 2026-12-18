"""Application entry point. Run with: python src/main.py (from the project root)."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.console import ExitProgram, print_error, print_header, print_success  # noqa: E402
from cli.main_menu import run_main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import TABLE_NAMES, db_manager, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def startup() -> bool:
    """Select the database, verify the connection and print the table structure."""
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print_header("Library Management System")
    print(f"Database mode : {mode}")
    print(f"Database file : {db_manager.db_path}")

    if not init_database():
        print_error("Database initialization failed. Check file permissions for the data directory.")
        return False
    if not db_manager.test_connection():
        print_error("Cannot connect to the database. Please check the database file path and permissions.")
        return False
    print_success("Database connection established.")

    for table in TABLE_NAMES:
        try:
            columns = db_manager.get_table_structure(table)
            print(f"\nTable '{table}' ({db_manager.get_row_count(table)} row(s)):")
            for column in columns:
                print(f"  - {column['name']:<14} {column['type']:<14} "
                      f"{'PRIMARY KEY' if column['pk'] else ''}")
        except Exception as exc:  # noqa: BLE001 - startup must not crash
            log_error("startup_table_info", str(exc))
            print_error(f"Could not read the structure of table '{table}'.")
            return False

    backup_service.start_periodic_backup()
    log_system_event("startup", "Library management system started")
    return True


def main() -> int:
    try:
        if not startup():
            print_error("The system cannot start. Please fix the issue above and try again.")
            return 1
        run_main_menu()
    except ExitProgram:
        pass
    except KeyboardInterrupt:
        print()
    except Exception as exc:  # noqa: BLE001 - final safety net
        log_error("main", f"{type(exc).__name__}: {exc}")
        print_error("An unexpected error occurred. Details were written to logs/system.log.")
        return 1
    finally:
        backup_service.stop()
        log_system_event("shutdown", "Library management system stopped")
        print("\nGoodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
