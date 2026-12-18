"""Entry point for the Library Management System (command-line)."""
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from config.settings import ensure_directories  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from utils.database import db_manager, describe_tables, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402
from services.auth_service import auth_service  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from ui.menus import run_main_menu  # noqa: E402


def _print_startup_report():
    print("=" * 64)
    print("  LIBRARY MANAGEMENT SYSTEM")
    print("=" * 64)
    print(f"Database mode : {db_mode_manager.current_mode}")
    print(f"Database file : {db_manager.db_path}")
    if db_mode_manager.message:
        print(f"Note          : {db_mode_manager.message}")
    connected = db_manager.test_connection()
    if connected:
        print("Connection    : OK")
        try:
            init_database()
        except Exception as exc:  # noqa: BLE001
            log_error("startup_init", str(exc))
            print("Warning       : database initialization reported a problem (see logs).")
        print("\nTable structure:")
        print(describe_tables())
    else:
        print("Connection    : FAILED - check the database file and permissions.")
        print("The program will continue, but database features will not work.")
    print()


def main():
    ensure_directories()
    try:
        db_mode_manager.select_database_mode(prefer_sqlite=True)
        _print_startup_report()
        log_system_event("startup", f"mode={db_mode_manager.current_mode}")
        backup_service.start_periodic_backup()
        run_main_menu()
    except (KeyboardInterrupt, EOFError):
        print("\nInput closed or interrupted.")
    except Exception as exc:  # noqa: BLE001
        log_error("main", str(exc))
        print("A fatal error occurred. Details were written to the system log.")
    finally:
        auth_service.logout()
        backup_service.stop_periodic_backup()
        log_system_event("shutdown", "system stopped")
    print("Goodbye!")


if __name__ == "__main__":
    main()
