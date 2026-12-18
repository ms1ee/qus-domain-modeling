"""Entry point for the Library Management System (run: python src/main.py)."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.console import ExitRequested  # noqa: E402
from cli.main_menu import run_main_menu, show_database_status  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import ensure_directories  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import db_manager  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main() -> int:
    print("=" * 60)
    print("  LIBRARY MANAGEMENT SYSTEM")
    print("=" * 60)
    try:
        ensure_directories()
    except OSError as exc:
        print(f"Warning: could not create output directories: {exc}")

    db_mode_manager.select_database_mode(prefer_sqlite=True)
    print("Database initialization:")
    show_database_status()

    backup_service.start_periodic_backup()
    log_system_event("SYSTEM_START", f"database={db_manager.db_path}")

    try:
        run_main_menu()
    except (ExitRequested, KeyboardInterrupt):
        pass
    finally:
        backup_service.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("SYSTEM_STOP", "normal shutdown")

    print("\nThank you for using the Library Management System. Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
