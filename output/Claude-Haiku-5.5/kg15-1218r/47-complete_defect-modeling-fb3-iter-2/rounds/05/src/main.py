"""Entry point for the Library Management System (command-line, SQLite backend)."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from ui.console import ExitApplication, InputAborted, print_header  # noqa: E402
from ui.menus import run_main_menu  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def startup():
    """Report database status, verify the PRD tables and start automatic backups."""
    print_header("LIBRARY MANAGEMENT SYSTEM")
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode: {mode}")
    init_database(verbose=True)
    connected = db_manager.test_connection()
    print(f"Database connection: {'OK' if connected else 'FAILED'}")
    if not connected:
        print("Warning: the database is unavailable. Some functions may not work.")
    backup_service.start_auto_backup()
    log_system_event("STARTUP", f"mode={mode} connected={connected}")


def main():
    exit_code = 0
    try:
        startup()
        run_main_menu()
    except ExitApplication:
        pass
    except (InputAborted, KeyboardInterrupt):
        print("\nInput closed. Exiting.")
    except Exception as exc:  # the program must not crash silently
        log_error("MAIN", str(exc))
        print("A fatal error occurred. Details were written to logs/system.log.")
        exit_code = 1
    finally:
        log_system_event("SHUTDOWN", "system stopped")
        backup_service.stop_auto_backup()
    print("Thank you for using the Library Management System. Goodbye!")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
