"""Entry point of the Library Management System.

Run with:  python src/main.py
"""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from config.settings import ensure_directories  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event, log_error  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from cli.menus import main_menu, ExitProgram  # noqa: E402


def main():
    ensure_directories()
    print("=" * 60)
    print(" Library Management System")
    print("=" * 60)
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    if not init_database():
        print("The database is not ready. Please fix the problem above and restart.")
        return 1

    backup_service.start_periodic_backup()
    log_system_event("STARTUP", "library system started")
    exit_code = 0
    try:
        main_menu()
    except ExitProgram:
        pass
    except (EOFError, KeyboardInterrupt):
        print("\nInput closed. Exiting.")
    except Exception as exc:  # the program must not crash with a traceback
        log_error("MAIN", str(exc))
        print("An unexpected error occurred. See logs/system.log for details.")
        exit_code = 1
    finally:
        backup_service.stop_periodic_backup()
        db_manager.close_all()
    log_system_event("SHUTDOWN", "library system stopped")
    print("Goodbye!")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
