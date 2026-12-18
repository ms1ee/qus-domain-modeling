"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import BACKUP_INTERVAL_HOURS, ensure_directories  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from ui.console import ExitProgram, print_title  # noqa: E402
from ui.main_menu import run_main_menu  # noqa: E402
from utils.database import DatabaseError, db_manager, describe_tables  # noqa: E402
from utils.logger import log_error  # noqa: E402


def report_startup():
    """Create output directories, connect to the database and report its status."""
    print_title("Library Management System - Starting up")
    try:
        ensure_directories()
    except OSError as exc:
        print(f"[!] Could not create output directories: {exc}")
        log_error("startup", f"directory creation failed: {exc}")

    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    if mode:
        print(f"[OK] Database connection established ({mode}): {db_manager.db_path}")
    else:
        print("[!] Database connection FAILED. Check the database path and permissions.")
        return

    try:
        for table, columns in describe_tables().items():
            print(f"[OK] Table '{table}' is accessible. Structure:")
            for column in columns:
                flags = []
                if column.get("pk"):
                    flags.append("PRIMARY KEY")
                if column.get("notnull"):
                    flags.append("NOT NULL")
                print(f"       {column['name']:<14} {str(column['type']):<12} {' '.join(flags)}")
    except DatabaseError as exc:
        print(f"[!] Could not read table structure: {exc}")


def main():
    try:
        report_startup()
        backup_service.start_periodic_backup(BACKUP_INTERVAL_HOURS)
        run_main_menu()
    except ExitProgram:
        pass
    except KeyboardInterrupt:
        print()
    except Exception as exc:  # the program must never crash
        log_error("main", repr(exc))
        print("[!] An unexpected error occurred. Details were written to logs/system.log.")
    finally:
        backup_service.stop_periodic_backup()
        db_manager.close_all()
        print("Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
