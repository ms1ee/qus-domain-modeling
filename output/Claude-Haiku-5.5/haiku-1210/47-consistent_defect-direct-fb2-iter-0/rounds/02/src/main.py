"""Entry point for the Library Management System.

Run from the project root with:  python src/main.py
"""

from cli.console import ExitProgram
from cli.menus import main_menu
from config.database_mode import db_mode_manager
from config.settings import ensure_directories
from services.backup_service import backup_service
from utils.database import db_manager, report_database_status
from utils.logger import log_system_event


def main() -> None:
    ensure_directories()
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print("=" * 72)
    print(" LIBRARY MANAGEMENT SYSTEM")
    print("=" * 72)
    print(f"Mode: {mode}")
    if not report_database_status():
        print("Warning: database problems were detected. Some functions may be unavailable.")
    log_system_event("startup", f"mode={mode}")
    backup_service.start_periodic_backup()
    try:
        main_menu()
    except ExitProgram:
        pass
    finally:
        backup_service.stop()
        db_manager.close_all()
        log_system_event("shutdown", "system stopped")
        print("Goodbye!")


if __name__ == "__main__":
    main()
