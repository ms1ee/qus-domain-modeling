"""Entry point of the Library Management System."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from ui.console import ExitApp  # noqa: E402
from ui.main_menu import run_main_menu  # noqa: E402
from utils.backup import backup_manager  # noqa: E402
from utils.chart_generator import chart_generator  # noqa: E402
from utils.database import db_manager, init_database, report_database_status  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main():
    print("Starting Library Management System...")
    ready = init_database()
    report_database_status()
    if not ready:
        print("Database initialisation failed. Check the settings in config/settings.py and file permissions.")
        return 1
    chart_generator.cleanup_old_charts()
    backup_manager.start_periodic_backup()
    log_system_event("STARTUP", "application started")
    try:
        run_main_menu()
    except ExitApp:
        pass
    finally:
        log_system_event("SHUTDOWN", "application stopped")
        backup_manager.stop_periodic_backup()
        db_manager.close_all()
    print("Thank you for using the Library Management System. Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
