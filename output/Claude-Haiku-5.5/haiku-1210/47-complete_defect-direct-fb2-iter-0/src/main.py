"""Entry point for the Library Management System."""
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from config import settings  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from utils.backup import backup_manager  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402
from ui.menus import run_application  # noqa: E402


def main():
    settings.ensure_directories()
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode: {mode}")
    if not init_database():
        print("Startup aborted: the database is not available. See logs/system.log for details.")
        return 1
    backup_manager.start_auto_backup()
    log_system_event("STARTUP", f"mode={mode}")
    try:
        run_application()
    except (KeyboardInterrupt, EOFError):
        print("\nInput closed. Shutting down.")
    except Exception as exc:  # noqa: BLE001
        log_error("MAIN", f"unexpected error: {exc.__class__.__name__}: {exc}")
        print("An unexpected error occurred. Details were written to logs/system.log.")
        return 1
    finally:
        backup_manager.stop_auto_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "system stopped")
    print("System stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
