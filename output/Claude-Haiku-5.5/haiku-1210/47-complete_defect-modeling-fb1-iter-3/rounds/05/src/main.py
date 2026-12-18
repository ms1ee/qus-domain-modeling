"""Entry point for the Library Management System."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.console import ExitProgram, print_header  # noqa: E402
from cli.menus import main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import ensure_directories  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from services.user_service import user_service  # noqa: E402
from utils.database import TABLE_NAMES, DatabaseError, db_manager  # noqa: E402


def startup_report():
    """Report database connection status and table structure. Returns True if healthy."""
    print_header("DATABASE INITIALIZATION")
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"  Mode          : {mode}")
    print(f"  Database file : {db_manager.db_path}")
    healthy = True
    if db_manager.test_connection():
        print("  Connection    : OK")
    else:
        print("  Connection    : FAILED (check the database file and permissions)")
        return False
    for table in TABLE_NAMES:
        try:
            columns = db_manager.describe_table(table)
        except (DatabaseError, ValueError):
            print(f"  Table '{table}': NOT ACCESSIBLE")
            healthy = False
            continue
        print(f"  Table '{table}': OK, {len(columns)} columns")
        for column in columns:
            key = "PK" if column["pk"] else ""
            print(f"      {column['name']:<14} {(column['type'] or ''):<14} {key}")
    return healthy


def main():
    ensure_directories()
    healthy = startup_report()
    if healthy:
        created, message = user_service.ensure_default_admin()
        if created:
            print(f"  {message}")
        backup_service.start_periodic_backup()
    else:
        print("  Warning: the database is not fully available; some functions may fail.")
    try:
        main_menu()
    except ExitProgram:
        pass
    finally:
        backup_service.stop_periodic_backup()
        db_manager.close_all()
    print("Goodbye!")


if __name__ == "__main__":
    main()
