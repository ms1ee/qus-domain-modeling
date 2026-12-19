"""Entry point for the Library Management System."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import BACKUP_INTERVAL_HOURS, ensure_directories  # noqa: E402
from cli.menus import print_table, run_main_menu  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import db_manager  # noqa: E402
from utils.logger import log_error  # noqa: E402


def start_up():
    """Prepare directories, connect to the database and report its status."""
    try:
        ensure_directories()
    except OSError as exc:
        print(f"Warning: could not create output directories: {exc}")

    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    if mode:
        print(f"Database mode: {mode}")
    else:
        print("Database mode: UNAVAILABLE (check the log for details)")

    connected = db_manager.test_connection()
    print("Database connection: " + ("OK" if connected else "FAILED"))
    if connected:
        for table, columns in db_manager.describe_tables().items():
            print(f"\nTable '{table}' structure:")
            print_table(columns, ["name", "type", "notnull", "pk"])

    backup_service.start_periodic_backup(BACKUP_INTERVAL_HOURS)


def main():
    try:
        start_up()
        run_main_menu()
    except (KeyboardInterrupt, EOFError):
        print("\nSession terminated. Goodbye!")
    except Exception as exc:
        log_error("main", str(exc))
        print("An unexpected error occurred. Details were written to the system log.")
    finally:
        backup_service.stop_periodic_backup()


if __name__ == "__main__":
    main()
