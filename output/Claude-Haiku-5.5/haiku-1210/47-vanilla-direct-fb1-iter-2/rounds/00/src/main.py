"""Entry point of the Library Management System.

Run with:  python src/main.py   (from the project root)
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.console import InputClosedError, print_banner  # noqa: E402
from cli.main_menu import run_main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import AUTO_BACKUP_INTERVAL_HOURS, ensure_directories  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from services.user_service import user_service  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def startup() -> None:
    """Report database status, prepare tables and the default administrator."""
    ensure_directories()
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode : {mode}")
    print(f"Database file : {db_manager.db_path}")
    if not db_manager.test_connection():
        print("Database connection: FAILED - check the database path and file permissions.")
        print("The program will continue, but database features are unavailable.")
        return
    print("Database connection: OK")
    if init_database():
        print("Tables        : user, book, user_book are ready")
    else:
        print("Tables        : initialisation reported problems (see logs/system.log)")
    for table, columns in db_manager.describe_tables().items():
        names = ", ".join(f"{c['name']} {c['type']}" for c in columns)
        print(f"  {table}({names})")
    if user_service.ensure_default_admin():
        print("Default administrator created -> Student ID: admin, Password: admin123")
        print("Please change this password after your first login.")
    backup_service.start_auto_backup(AUTO_BACKUP_INTERVAL_HOURS)
    print("Automatic daily backups are enabled (data/backup).")


def main() -> int:
    try:
        print_banner("Library Management System")
        startup()
        run_main_menu()
    except InputClosedError:
        print("\nInput closed. Exiting the system.")
    except KeyboardInterrupt:
        print("\nInterrupted. Exiting the system.")
    finally:
        backup_service.stop_auto_backup()
        db_manager.close_all()
        log_system_event("shutdown", "system stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
