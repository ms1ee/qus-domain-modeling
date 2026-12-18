"""Entry point: python src/main.py (run from the project root)."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.main_menu import MainMenu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import APP_NAME, APP_VERSION, ensure_directories  # noqa: E402
from services.auth_service import auth_service  # noqa: E402
from utils.backup import backup_manager  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main():
    ensure_directories()
    print(f"Starting {APP_NAME} v{APP_VERSION} ...")
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    if not init_database(verbose=True):
        print("[ERROR] Database initialization failed. The system cannot start. "
              "Check the permissions of the data/ directory.")
        return 1
    backup_manager.start_periodic_backup()
    log_system_event("STARTUP", f"{APP_NAME} v{APP_VERSION} started")
    try:
        MainMenu().run()
    except (KeyboardInterrupt, EOFError):
        print("\nSession interrupted. Goodbye!")
    finally:
        auth_service.logout()
        log_system_event("SHUTDOWN", "system stopped")
        db_manager.close_all()
    return 0


if __name__ == "__main__":
    sys.exit(main())
