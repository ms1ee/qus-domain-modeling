"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.console import ExitProgram, error  # noqa: E402
from cli.main_menu import run_main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from services.auth_service import auth_service  # noqa: E402
from services.system_service import system_service  # noqa: E402
from utils.database import ensure_default_admin, report_database_status  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def main():
    exit_code = 0
    try:
        db_mode_manager.select_database_mode(prefer_sqlite=True)
        report_database_status()
        ensure_default_admin(verbose=True)
        system_service.start_auto_backup(run_immediately=True)
        log_system_event("SYSTEM_START", "Library management system started")
        run_main_menu()
    except ExitProgram:
        pass
    except KeyboardInterrupt:
        print()
    except Exception as exc:  # noqa: BLE001
        log_error("MAIN", str(exc))
        error("A fatal error occurred. Details were written to logs/system.log.")
        exit_code = 1
    finally:
        auth_service.logout()
        system_service.stop_auto_backup()
        log_system_event("SYSTEM_STOP", "Library management system stopped")
    print("Thank you for using the Library Management System. Goodbye!")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
