"""Entry point of the Library Management System (run: python src/main.py)."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import ensure_directories  # noqa: E402
from services.user_service import user_service  # noqa: E402
from ui.console import ExitProgram  # noqa: E402
from ui.screens import main_menu  # noqa: E402
from utils.backup import backup_manager  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main():
    ensure_directories()
    print("Starting Library Management System...")
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    init_database()
    user_service.ensure_default_admin()
    backup_manager.create_backup()
    backup_manager.start_periodic_backup()
    log_system_event("STARTUP", "Library Management System started")
    try:
        main_menu()
    except (ExitProgram, KeyboardInterrupt):
        pass
    finally:
        backup_manager.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "Library Management System stopped")
    print("Thank you for using the Library Management System. Goodbye!")


if __name__ == "__main__":
    main()
