"""Entry point for the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)


def main():
    from config.database_mode import db_mode_manager
    from utils.database import db_manager, init_database
    from utils.logger import log_system_event
    from services.backup_service import backup_service
    from cli.menus import run

    db_mode_manager.select_database_mode(prefer_sqlite=True)
    init_database()
    log_system_event("startup", f"database mode={db_mode_manager.current_mode}")
    backup_service.start_periodic_backup()
    try:
        run()
    finally:
        backup_service.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("shutdown", "system stopped")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nInterrupted. Goodbye!")
