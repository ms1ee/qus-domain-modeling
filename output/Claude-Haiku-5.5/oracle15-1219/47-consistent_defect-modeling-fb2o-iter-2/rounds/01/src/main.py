"""Entry point for the Library Management System.

Run with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.menus import run_app  # noqa: E402
from config.settings import APP_NAME, APP_VERSION  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main():
    print(f"=== {APP_NAME} v{APP_VERSION} ===")
    try:
        database_ready = init_database()
    except Exception as exc:  # friendly failure instead of a crash
        log_system_event("STARTUP_FAILED", str(exc))
        print(f"[ERROR] Database initialization failed: {exc}")
        database_ready = False

    if not database_ready:
        print("The system cannot start without a working database. Please check the configuration.")
        return 1

    log_system_event("SYSTEM_START", f"{APP_NAME} v{APP_VERSION} started")
    backup_service.start_periodic_backup()

    try:
        run_app()
    except (KeyboardInterrupt, EOFError):
        print("\nGoodbye!")
        log_system_event("SYSTEM_EXIT", "Interrupted by user")
    except Exception as exc:
        log_system_event("SYSTEM_ERROR", str(exc))
        print(f"[ERROR] Unexpected error: {exc}. The system will close.")
        return 1
    finally:
        backup_service.stop_periodic_backup()
    return 0


if __name__ == "__main__":
    sys.exit(main())
