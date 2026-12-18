"""Entry point for the Library Management System."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.settings import APP_NAME, APP_VERSION, AUTO_BACKUP_INTERVAL_HOURS, ensure_directories  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from services.auth_service import auth_service  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from services.user_service import user_service  # noqa: E402
from ui.menus import main_menu  # noqa: E402


def startup():
    """Report database status, prepare tables and start background services."""
    ensure_directories()
    print("=" * 64)
    print(f" {APP_NAME} v{APP_VERSION}")
    print("=" * 64)
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    db_mode_manager.switch_to_sqlite()
    print(f"Database mode: {db_mode_manager.mode.upper()}")
    ready = init_database(verbose=True)
    if ready:
        if user_service.ensure_default_admin():
            print("Default administrator created: student ID 'admin', password 'admin123'.")
            print("Please change this password after your first login.")
        backup_service.start_auto_backup(AUTO_BACKUP_INTERVAL_HOURS)
    else:
        print("WARNING: The database is not available. Fix the configuration and restart.")
    return ready


def main():
    try:
        startup()
        main_menu()
        print("Goodbye!")
    except KeyboardInterrupt:
        print("\nInterrupted. Exiting the system.")
    finally:
        auth_service.logout()
        backup_service.stop_auto_backup()
        db_manager.close_all()


if __name__ == "__main__":
    main()
