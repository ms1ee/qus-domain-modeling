"""Application entry point: run with `python src/main.py` from the project root."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS, ensure_directories  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from ui.console import (ExitProgram, print_error, print_info, print_section,  # noqa: E402
                        print_success, print_table, print_title)
from ui.main_menu import main_menu  # noqa: E402
from utils.database import DatabaseError, db_manager, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def startup():
    print_title("LIBRARY MANAGEMENT SYSTEM - STARTUP")
    try:
        ensure_directories()
    except OSError as exc:
        log_error("startup", f"directory creation failed: {exc}")
        print_error(f"Could not create output directories: {exc.strerror or exc}")
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    print_info(f"Database mode: {db_mode_manager.mode}")
    print_info(f"Database file: {db_manager.db_path}")
    if db_manager.test_connection():
        print_success("Database connection established.")
    else:
        print_error("Could not connect to the database. Check the path in config/settings.py.")
    try:
        init_database()
        structure = db_manager.describe_tables()
        for table, columns in structure.items():
            count = db_manager.execute_query(f"SELECT COUNT(*) AS cnt FROM {table}")[0]["cnt"]
            print_section(f"Table '{table}' ({count} row(s))")
            rows = [[c["name"], c["type"], c["notnull"], c["dflt_value"], c["pk"]] for c in columns]
            print_table(["Column", "Type", "NotNull", "Default", "PK"], rows)
        print_success("Tables user, book and user_book are accessible.")
    except DatabaseError as exc:
        print_error(f"Database initialisation failed: {exc}")
    except Exception as exc:
        log_error("startup", repr(exc))
        print_error("Unexpected error during database initialisation (see the log).")
    backup_service.start_auto_backup(BACKUP_INTERVAL_HOURS)
    print_info(f"Automatic backups every {BACKUP_INTERVAL_HOURS} hour(s) into {FILE_PATHS['backup_dir']}")
    log_system_event("STARTUP", "system started")


def main():
    try:
        startup()
        main_menu()
    except ExitProgram:
        pass
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        log_error("main", repr(exc))
        print_error(f"A fatal error occurred. Details were written to {FILE_PATHS['log_file']}.")
    finally:
        backup_service.stop_auto_backup()
        log_system_event("SHUTDOWN", "system stopped")
    print("\nThank you for using the Library Management System. Goodbye!")


if __name__ == "__main__":
    main()
