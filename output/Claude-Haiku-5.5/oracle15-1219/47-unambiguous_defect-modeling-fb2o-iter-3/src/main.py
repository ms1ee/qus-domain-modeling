"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
"""

import sys

from cli.console import ExitProgram
from cli.menus import build_main_menu
from config.database_mode import db_mode_manager
from services.auth_service import auth_service
from services.backup_service import backup_service
from utils.database import db_manager, init_database
from utils.logger import log_system_event


def main() -> int:
    print("=" * 64)
    print(" LIBRARY MANAGEMENT SYSTEM")
    print("=" * 64)
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    if not init_database(verbose=True):
        print("Startup aborted: the database is not available. See logs/system.log for details.")
        return 1
    log_system_event("STARTUP", f"mode={db_mode_manager.current_mode}, db={db_manager.db_path}")
    backup_service.start_auto_backup()
    try:
        build_main_menu().run()
    except ExitProgram:
        pass
    finally:
        auth_service.logout()
        backup_service.stop_auto_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "program terminated")
    print("Thank you for using the Library Management System. Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
