"""Entry point for the Library Management System."""
import os
import sys

# Make the packages under src/ importable regardless of the current directory.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config.database_mode import db_mode_manager  # noqa: E402
from services.auth_service import auth_service  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from ui.console import ExitRequested  # noqa: E402
from ui.menus import LibraryApp  # noqa: E402
from utils.database import init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def main():
    log_system_event("STARTUP", "Library Management System starting")
    try:
        db_mode_manager.select_database_mode(prefer_sqlite=True)
        if not init_database():
            print("Database initialization failed. Check the data directory and permissions, then retry.")
            return 1
        backup_service.start_periodic_backup()
        app = LibraryApp()
        app.run()
    except ExitRequested:
        pass
    except KeyboardInterrupt:
        print()
    except Exception as exc:  # last-resort guard: never show a raw traceback
        log_error("main", str(exc))
        print("An unexpected error occurred. Details were written to logs/system.log.")
        return 1
    finally:
        auth_service.logout()
        backup_service.stop_periodic_backup()
        log_system_event("SHUTDOWN", "Library Management System stopped")
    print("Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
