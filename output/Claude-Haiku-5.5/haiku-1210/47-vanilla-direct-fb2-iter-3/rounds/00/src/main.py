"""Entry point for the Library Management System (command-line)."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from ui.menus import ExitApp, run_main_menu  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def startup():
    """Report database status and table structure at program start."""
    print("=" * 72)
    print("Library Management System".center(72))
    print("=" * 72)
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode   : {mode}")
    print(f"Database file   : {db_manager.db_path}")
    init_ok = init_database()
    connected = db_manager.test_connection()
    print(f"Initialisation  : {'OK' if init_ok else 'FAILED'}")
    print(f"Connection      : {'OK' if connected else 'FAILED - the program will run with limited functions'}")
    tables = db_manager.check_tables()
    for table, ok in tables.items():
        print(f"Table {table:<10}: {'accessible' if ok else 'NOT accessible'}")
    for table, columns in db_manager.describe_tables().items():
        names = ", ".join(str(column["name"]) for column in columns)
        print(f"  {table}({names})")
    log_system_event("startup", f"mode={mode} connected={connected}")
    return connected


def main():
    try:
        startup()
        backup_service.start_auto_backup()
        run_main_menu()
    except ExitApp:
        pass
    except KeyboardInterrupt:
        print()
    finally:
        backup_service.stop_auto_backup()
        db_manager.close_all()
        log_system_event("shutdown", "program exited")
        print("Goodbye!")


if __name__ == "__main__":
    main()
