"""Entry point for the Library Management System (run: python src/main.py)."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config import settings  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from cli.io_utils import ExitProgram  # noqa: E402
from cli.main_menu import run_main_menu  # noqa: E402
from utils.backup import backup_manager  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main() -> int:
    print("=" * 60)
    print(f" {settings.APP_NAME} v{settings.APP_VERSION}")
    print("=" * 60)
    settings.ensure_directories()
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    if not init_database():
        print("WARNING: database initialisation reported problems. Some functions may be unavailable.")
    backup_manager.start_auto_backup()
    log_system_event("STARTUP", f"{settings.APP_NAME} v{settings.APP_VERSION} started")
    try:
        run_main_menu()
    except ExitProgram:
        pass
    except KeyboardInterrupt:
        print()
    finally:
        backup_manager.stop_auto_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "System stopped")
    print("Thank you for using the Library Management System. Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
