"""Entry point of the Library Management System.

Run from the project root:  python src/main.py
"""
import sys

from config.database_mode import db_mode_manager
from config.settings import ensure_directories
from utils.backup import backup_manager
from utils.database import init_database
from utils.logger import log_system_event


def main():
    ensure_directories()
    print("=" * 60)
    print(" Library Management System")
    print("=" * 60)
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode        : {mode}")
    if not init_database():
        print("Cannot use the database. Please check the configuration and file permissions.")
        return 1

    backup_manager.start_periodic_backup()
    log_system_event("STARTUP", "Library Management System started")

    from cli.main_menu import run_main_menu

    try:
        run_main_menu()
    except (KeyboardInterrupt, SystemExit):
        print()
    except Exception as exc:  # last line of defence: never show a traceback to users
        from utils.logger import log_error
        log_error("MAIN", str(exc))
        print("An unexpected error occurred. The system is shutting down safely.")
    finally:
        log_system_event("SHUTDOWN", "Library Management System stopped")
        backup_manager.stop()
    print("Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
