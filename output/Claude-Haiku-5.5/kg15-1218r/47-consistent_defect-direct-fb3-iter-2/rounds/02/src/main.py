"""Program entry point: initialises the database, starts background backups and runs the main menu."""

import sys

from cli.app import run_app
from cli.common import SessionEnded
from config.database_mode import db_mode_manager
from config.settings import ensure_directories
from services.backup_service import backup_service
from utils.database import db_manager, init_database
from utils.logger import log_error, log_system_event


def main():
    ensure_directories()
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print("=" * 64)
    print(" Library Management System")
    print(f" Database mode: {mode}")
    print("=" * 64)
    if not init_database():
        print("The database is unavailable. Please check the configuration and try again.")
        return 1
    backup_service.start_periodic_backup()
    log_system_event("STARTUP", f"Program started (database mode: {mode})")
    exit_code = 0
    try:
        run_app()
    except (SessionEnded, KeyboardInterrupt):
        print("\nSession ended.")
    except Exception as exc:  # noqa: BLE001 - shut down gracefully on unexpected failures
        log_error("MAIN", repr(exc))
        print("An unexpected error occurred. The system is shutting down safely.")
        exit_code = 1
    finally:
        db_manager.close_all()
    log_system_event("SHUTDOWN", "Program stopped")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
