"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
"""
import sys

from cli.common import ExitProgram
from cli.main_menu import run_main_menu
from config.database_mode import db_mode_manager
from config.settings import LIBRARY_SETTINGS
from services.auth_service import auth_service
from services.backup_service import backup_scheduler
from utils.database import db_manager, report_database_status
from utils.logger import log_error, log_system_event


def main():
    print("Starting Library Management System...")
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    if not report_database_status():
        print("The database is unavailable. Check the file permissions and restart the program.")
        return 1

    log_system_event("STARTUP", f"version={LIBRARY_SETTINGS['app_version']}")
    backup_scheduler.start()
    try:
        while True:
            try:
                run_main_menu()
                break
            except ExitProgram:
                break
            except KeyboardInterrupt:
                break
            except Exception as exc:
                log_error("main_loop", str(exc))
                print("An unexpected error occurred, but the system is still running. "
                      "Returning to the main menu.")
    finally:
        auth_service.logout()
        backup_scheduler.stop()
        log_system_event("SHUTDOWN", "program exited")
        db_manager.close_all()
    print("Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
