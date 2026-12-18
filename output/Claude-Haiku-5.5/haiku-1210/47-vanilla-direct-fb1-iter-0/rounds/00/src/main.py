"""Entry point of the Library Management System.

Run from anywhere with:  python src/main.py
"""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)


def main():
    from config.database_mode import db_mode_manager
    from config.settings import APP_NAME, APP_VERSION
    from ui.console import print_title
    from ui.main_menu import run_main_menu
    from utils.backup import backup_manager
    from utils.database import db_manager
    from utils.logger import log_system_event

    print_title(f"{APP_NAME} v{APP_VERSION}")
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"[DB] Active mode: {mode}")
    db_manager.report_status()
    backup_manager.start_periodic_backup()
    log_system_event("STARTUP", f"system started, database mode={mode}")
    try:
        run_main_menu()
    except (KeyboardInterrupt, EOFError):
        print("\nInterrupted. Shutting down...")
    finally:
        backup_manager.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "system stopped")
    print("Goodbye!")


if __name__ == "__main__":
    main()
