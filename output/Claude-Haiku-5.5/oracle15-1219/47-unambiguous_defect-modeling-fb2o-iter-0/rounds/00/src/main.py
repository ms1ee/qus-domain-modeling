"""Entry point of the Library Management System.

Run with:  python src/main.py   (from the project root)
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.settings import APP_NAME, APP_VERSION, ensure_directories  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from services.user_service import user_service  # noqa: E402
from ui.console import ExitProgram, ask_yes_no  # noqa: E402
from ui.menus import create_initial_admin, main_menu  # noqa: E402
from utils.chart_generator import chart_generator  # noqa: E402
from utils.database import db_manager, report_database_status  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def startup():
    """Prepare directories, report database status and start background maintenance."""
    ensure_directories()
    print(f"\nWelcome to the {APP_NAME} v{APP_VERSION}")
    print("-" * 60)
    report_database_status()
    print("-" * 60)
    chart_generator.clean_old_charts()
    backup_service.start_auto_backup()
    log_system_event("startup", f"{APP_NAME} v{APP_VERSION} started")
    if user_service.count_admins() == 0:
        create_initial_admin()


def main():
    try:
        startup()
        while True:
            main_menu()
            if ask_yes_no("Are you sure you want to exit the system?"):
                break
    except ExitProgram:
        pass
    except Exception as exc:
        log_error("main", repr(exc))
        print("A fatal error occurred. Details were written to the log file.")
    finally:
        backup_service.stop_auto_backup()
        db_manager.close_all()
        log_system_event("shutdown", f"{APP_NAME} stopped")
    print("Thank you for using the Library Management System. Goodbye!")


if __name__ == "__main__":
    main()
