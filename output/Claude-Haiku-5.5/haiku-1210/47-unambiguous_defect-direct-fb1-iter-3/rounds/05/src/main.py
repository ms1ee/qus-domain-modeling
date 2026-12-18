"""Entry point for the Library Management System (command-line)."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from services.auth_service import auth_service  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.chart_generator import chart_generator  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402
from ui.console import ExitApplication  # noqa: E402
from ui.main_menu import run_main_menu  # noqa: E402


def main():
    print("Library Management System - starting up...")
    try:
        db_mode_manager.select_database_mode(prefer_sqlite=True)
        init_database(verbose=True)
        chart_generator.clear_old_charts()
        backup_service.start_periodic_backup()
        log_system_event("startup", "system started")
        run_main_menu()
    except ExitApplication:
        pass
    except KeyboardInterrupt:
        print("\nInterrupted by user.")
    except Exception as exc:  # last-resort safety net
        log_error("main", repr(exc))
        print("A fatal error occurred. See logs/system.log for details.")
    finally:
        auth_service.logout()
        backup_service.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("shutdown", "system stopped")
        print("Goodbye!")


if __name__ == "__main__":
    main()
