"""Entry point for the Library Management System."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.settings import APP_NAME, DEFAULT_ADMIN_ID, DEFAULT_ADMIN_PASSWORD, ensure_directories  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from utils.backup import backup_manager  # noqa: E402
from utils.chart_generator import chart_generator  # noqa: E402
from utils.database import db_manager  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402
from services.user_service import user_service  # noqa: E402
from ui.console import SessionEnded, print_error, print_header, print_info, print_success  # noqa: E402
from ui.menus import main_menu, show_table_structure  # noqa: E402


def startup():
    """Prepare directories, connect to the database, and report status."""
    for path in ensure_directories():
        print_error(f"Cannot create directory: {path}")

    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print_header(f"{APP_NAME} - starting up")
    print(f"Database mode : {mode}")
    print(f"Database file : {db_manager.db_path}")

    if db_manager.test_connection():
        print_success("Database connection established.")
        show_table_structure()
        if user_service.ensure_default_admin():
            print_info(
                f"Default administrator account ready: ID '{DEFAULT_ADMIN_ID}', "
                f"password '{DEFAULT_ADMIN_PASSWORD}'. Change this password after first login."
            )
    else:
        print_error("Could not connect to the database. Check file permissions. "
                    "The system will continue with limited functionality.")

    try:
        chart_generator.cleanup_old_charts()
    except Exception as exc:  # keep startup robust
        log_error("STARTUP", f"chart cleanup failed: {exc}")

    backup_manager.start_periodic_backup()
    log_system_event("STARTUP", f"mode={mode} db={db_manager.db_path}")


def main():
    try:
        startup()
    except Exception as exc:
        log_error("STARTUP", f"{type(exc).__name__}: {exc}")
        print_error("Startup encountered an error. Details were written to logs/system.log.")

    try:
        main_menu()
    except SessionEnded:
        pass
    print("\nThank you for using the Library Management System. Goodbye!")
    log_system_event("SHUTDOWN", "program exited normally")
    db_manager.close_all()


if __name__ == "__main__":
    main()
