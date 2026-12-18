"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
"""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)
os.chdir(PROJECT_ROOT)


def main():
    try:
        from cli.console import SessionExit, print_banner
        from cli.main_menu import MainMenu
        from config.database_mode import db_mode_manager
        from utils.backup import backup_manager
        from utils.database import db_manager, report_database_status
        from utils.logger import log_error, log_system_event
    except Exception as exc:
        print(f"Startup failed while loading modules: {exc}")
        return 1

    print_banner("Library Management System")
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode: {mode}")
    if not report_database_status():
        print("The database is not accessible. Check the data directory permissions and restart.")
        return 1

    backup_manager.start_periodic_backup()
    log_system_event("startup", f"database mode={mode}")
    try:
        MainMenu().run()
    except SessionExit:
        print()
    except KeyboardInterrupt:
        print()
    except Exception as exc:
        log_error("main", str(exc))
        print("An unexpected error occurred. The system is shutting down safely.")
    finally:
        backup_manager.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("shutdown", "normal")
    print("Thank you for using the Library Management System. Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
