"""Entry point for the Library Management System (run: python src/main.py)."""
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from cli.console import InputClosed  # noqa: E402
from cli.menus import build_main_menu  # noqa: E402
from config import settings  # noqa: E402


def main():
    print("=" * 60)
    print("  Library Management System")
    print("=" * 60)
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode: {mode}")
    if not init_database(verbose=True):
        print("Cannot continue without a working database. Check config/settings.py.")
        return 1

    backup_service.start_periodic_backup()
    print(f"Automatic backups are enabled (saved to {settings.FILE_PATHS['backup_dir']}).")
    log_system_event("STARTUP", f"database={db_manager.db_path}")
    exit_code = 0
    try:
        build_main_menu().run()
    except (InputClosed, KeyboardInterrupt):
        print("\nInput closed. Exiting.")
    except Exception as exc:  # last-resort guard
        log_error("main", repr(exc))
        print("An unexpected error occurred. Details were written to logs/system.log.")
        exit_code = 1
    finally:
        backup_service.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "system stopped")
    print("Goodbye!")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
