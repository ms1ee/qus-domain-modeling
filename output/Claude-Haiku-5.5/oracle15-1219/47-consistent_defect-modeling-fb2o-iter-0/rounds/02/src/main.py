"""Entry point for the Library Management System.

Run from the project root with: python src/main.py
"""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import DEFAULT_ADMIN_ID, DEFAULT_ADMIN_PASSWORD  # noqa: E402
from ui.console import ExitProgram  # noqa: E402
from ui.menus import run_main_menu  # noqa: E402
from utils.backup import backup_manager  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def startup() -> None:
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print("Library Management System starting...")
    print(f"Database mode : {mode}")
    print(f"Database file : {db_manager.db_path}")
    connected = db_manager.test_connection()
    print("Database connection: " + ("OK" if connected else
                                     "FAILED (check the database path and permissions)"))
    if connected and init_database():
        print("Database tables: user, book, user_book are ready.")
        for table, columns in db_manager.describe_tables().items():
            names = ", ".join(col["name"] for col in columns)
            print(f"  {table}: {names}")
        print(f"Default administrator: {DEFAULT_ADMIN_ID} / {DEFAULT_ADMIN_PASSWORD} "
              "(please change this password)")
    else:
        print("Warning: database tables could not be verified. Some functions may fail.")
    backup_manager.start_periodic_backup()
    log_system_event("startup", f"mode={mode} connected={connected}")


def main() -> int:
    try:
        startup()
        run_main_menu()
    except ExitProgram:
        pass
    except KeyboardInterrupt:
        print()
    except Exception as exc:  # the program must not crash with a traceback
        log_error("main", str(exc))
        print(f"A fatal error occurred: {exc}. Please check logs/system.log.")
        return 1
    finally:
        log_system_event("shutdown", "system stopped")
        db_manager.close_all()
    print("Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
