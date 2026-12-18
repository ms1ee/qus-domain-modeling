"""Entry point of the Library Management System (run: python src/main.py)."""
import sys

from config.database_mode import db_mode_manager
from services.data_service import periodic_backup_scheduler
from ui.console import print_error, print_title
from ui.menus import run_main_menu
from utils.database import db_manager, init_database
from utils.logger import log_error, log_system_event


def main():
    print_title("LIBRARY MANAGEMENT SYSTEM")
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode: {mode}")
    if not init_database(report=True):
        print_error("The database is unavailable. Some functions will not work until it is fixed.")
    log_system_event("startup", f"database mode={mode}")
    periodic_backup_scheduler.start()
    try:
        while True:
            try:
                result = run_main_menu()
                if result == "exit":
                    break
            except (KeyboardInterrupt, EOFError):
                print("\nInterrupted.")
                break
            except Exception as exc:
                log_error("main", str(exc))
                print_error("An unexpected error occurred and was logged. Returning to the main menu.")
    finally:
        periodic_backup_scheduler.stop()
        db_manager.close_all()
        log_system_event("shutdown", "system stopped")
    print("Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
