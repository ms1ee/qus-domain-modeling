"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.main_menu import build_main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import ensure_directories  # noqa: E402
from services.data_service import auto_backup_scheduler  # noqa: E402
from services.user_service import user_service  # noqa: E402
from utils.database import db_manager  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def startup() -> None:
    print("=" * 60)
    print("  Library Management System")
    print("=" * 60)
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode: {mode}")
    try:
        ensure_directories()
    except OSError as exc:
        print(f"Warning: could not create output directories: {exc}")
        log_error("startup", str(exc))
    if db_manager.test_connection():
        print(f"Database connection: OK ({db_manager.db_path})")
        try:
            for table, columns in db_manager.get_table_structure().items():
                names = ", ".join(f"{col['name']} ({col['type']})" for col in columns)
                print(f"  table '{table}': {names}")
        except Exception as exc:
            log_error("startup_structure", str(exc))
            print("Warning: could not read the table structure.")
        try:
            if user_service.ensure_default_admin():
                print("Default administrator created: user 'admin', password 'admin123'.")
                print("Please change this password after your first login.")
        except Exception as exc:
            log_error("startup_admin", str(exc))
    else:
        print("Database connection: FAILED. Check the database file permissions.")
        print("The menus remain available, but database operations will report errors.")
    try:
        auto_backup_scheduler.start()
    except Exception as exc:
        log_error("startup_backup", str(exc))
        print("Warning: automatic backup could not be started.")
    log_system_event("startup", "system started")


def main() -> None:
    try:
        startup()
    except Exception as exc:
        log_error("startup", f"{type(exc).__name__}: {exc}")
        print("Startup encountered an error, but the program will continue.")
    try:
        build_main_menu().run()
    except KeyboardInterrupt:
        pass
    finally:
        auto_backup_scheduler.stop()
        db_manager.close_all()
        log_system_event("shutdown", "system exited")
    print("Goodbye!")


if __name__ == "__main__":
    main()
