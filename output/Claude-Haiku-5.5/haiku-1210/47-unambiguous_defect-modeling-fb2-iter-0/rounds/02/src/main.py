"""Entry point of the Library Management System."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import APP_NAME, APP_VERSION  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402
from services.user_service import user_service  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from ui.console import ExitApplication, print_error, print_info  # noqa: E402
from ui.main_menu import run_main_menu  # noqa: E402


def main() -> int:
    """Start the system: initialise the database, then run the main menu."""
    print(f"Starting {APP_NAME} v{APP_VERSION} ...")
    db_mode_manager.select_database_mode(prefer_sqlite=True)

    if not init_database(verbose=True):
        print_error("Database is not available. Check the configuration and try again.")
        return 1

    ok, message = user_service.ensure_default_admin()
    if message:
        print_info(message)
    if not ok:
        print_error("Could not verify the administrator account.")

    backup_service.start_auto_backup()
    log_system_event("STARTUP", f"{APP_NAME} v{APP_VERSION} started")

    try:
        run_main_menu()
    except ExitApplication:
        pass
    except KeyboardInterrupt:
        print()
    finally:
        backup_service.stop_auto_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "System stopped")

    print("Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
