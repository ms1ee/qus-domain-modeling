"""Entry point for the Library Management System.

Run with: python src/main.py
The project root (the parent of src/) becomes the working directory so that
relative paths such as data/ and logs/ resolve consistently.
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)
os.chdir(os.path.dirname(SRC_DIR))

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import APP_NAME  # noqa: E402
from ui.console import ExitProgram  # noqa: E402
from ui.main_menu import build_main_menu  # noqa: E402
from utils.backup_manager import AutoBackupThread  # noqa: E402
from utils.database import db_manager, describe_table  # noqa: E402
from utils.logger import log_system_event  # noqa: E402

TABLES = ("user", "book", "user_book")


def startup():
    """Initialise the database, report its status and start automatic backups."""
    print(f"=== {APP_NAME} ===")
    try:
        mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    except Exception as exc:  # defensive: startup must never crash
        print(f"Database initialisation problem: {exc}")
        mode = "unknown"
    connected = db_manager.test_connection()
    print(f"Database mode : {mode}")
    print(f"Database file : {db_manager.db_path}")
    print(f"Connection    : {'OK' if connected else 'FAILED'}")
    if connected:
        for table in TABLES:
            try:
                columns = describe_table(table)
            except Exception as exc:
                print(f"  Could not read table '{table}': {exc}")
                continue
            print(f"  Table '{table}':")
            for col in columns:
                pk = " (PK)" if col.get("pk") else ""
                print(f"    - {col['name']:<14} {str(col['type']):<14}{pk}")
    else:
        print("The database is unavailable. Check the data/ directory permissions.")
    thread = AutoBackupThread()
    thread.start()
    log_system_event("STARTUP", f"mode={mode} connected={connected}")


def main():
    startup()
    try:
        build_main_menu().run()
    except ExitProgram:
        pass
    except KeyboardInterrupt:
        print()
    print("Thank you for using the library system. Goodbye!")


if __name__ == "__main__":
    main()
