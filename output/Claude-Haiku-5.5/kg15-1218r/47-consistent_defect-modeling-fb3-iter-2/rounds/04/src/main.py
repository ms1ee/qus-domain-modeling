"""Entry point for the Library Management System (run with: python src/main.py)."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from cli.console import ExitApplication  # noqa: E402
from cli.main_menu import build_main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import APP_NAME, APP_VERSION, ensure_directories  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from services.user_service import (  # noqa: E402
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_PASSWORD,
    user_service,
)
from utils.database import report_database_status  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def start_up() -> bool:
    """Prepare directories, database and background tasks. Returns True if the database is usable."""
    ensure_directories()
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    print("=" * 64)
    print(f" {APP_NAME} v{APP_VERSION}")
    print("=" * 64)
    connected = report_database_status()
    if connected:
        if user_service.ensure_default_admin():
            print(f"  [INFO] Default administrator created: ID '{DEFAULT_ADMIN_ID}', "
                  f"password '{DEFAULT_ADMIN_PASSWORD}'. Please change it after first login.")
        backup_service.start_periodic_backup()
    else:
        print("  [WARNING] The database is unavailable. Data features will report errors.")
    log_system_event("STARTUP", f"{APP_NAME} v{APP_VERSION} started; database connected={connected}")
    return connected


def main() -> int:
    connected = False
    try:
        connected = start_up()
        build_main_menu().run()
    except ExitApplication:
        pass
    except KeyboardInterrupt:
        print()
    except Exception as exc:  # Last-resort guard so the program exits cleanly.
        log_error("MAIN", f"{type(exc).__name__}: {exc}")
        print("  ! An unexpected error occurred. Details were written to logs/system.log.")
    finally:
        backup_service.stop_periodic_backup()
        if connected:
            backup_service.create_backup()
        log_system_event("SHUTDOWN", "Application closed")
    print("Thank you for using the Library Management System. Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
