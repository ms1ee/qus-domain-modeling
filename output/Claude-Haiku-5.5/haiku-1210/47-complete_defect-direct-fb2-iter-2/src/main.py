"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import APP_NAME, ensure_directories  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from ui.menus import MenuApp  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main() -> int:
    print(f"Starting {APP_NAME}...")
    try:
        ensure_directories()
    except OSError as exc:
        print(f"[ERROR] Cannot create output directories: {exc}")
        return 1

    if not init_database(verbose=True):
        print("[ERROR] Database initialization failed. Check the settings in config/settings.py.")
        return 1

    log_system_event("STARTUP", f"mode={db_mode_manager.get_current_mode()}")
    backup_service.start_periodic_backup()
    try:
        MenuApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\nInterrupted. Exiting...")
    finally:
        backup_service.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "normal")
    print("Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
