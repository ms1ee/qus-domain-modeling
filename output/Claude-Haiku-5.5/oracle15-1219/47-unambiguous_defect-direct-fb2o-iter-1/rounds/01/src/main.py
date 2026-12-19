"""Entry point for the Library Management System.

Run with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import APP_VERSION, ensure_directories  # noqa: E402
from ui.menus import MenuApp  # noqa: E402
from utils.backup import backup_manager  # noqa: E402
from utils.database import report_database_status  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main():
    ensure_directories()
    print(f"Library Management System v{APP_VERSION}")
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    report_database_status()
    backup_manager.start_periodic_backup()
    log_system_event("startup", f"version={APP_VERSION}")
    try:
        MenuApp().run()
    except KeyboardInterrupt:
        print("\nInterrupted. Exiting...")
    finally:
        backup_manager.stop_periodic_backup()
        log_system_event("shutdown", "program terminated")


if __name__ == "__main__":
    main()
