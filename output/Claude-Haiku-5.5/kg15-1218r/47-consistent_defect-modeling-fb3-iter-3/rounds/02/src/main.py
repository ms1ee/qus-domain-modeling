"""Entry point of the Library Management System.

Run from the project root with:  python src/main.py
"""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)


def main():
    from cli.console import ExitProgram
    from cli.main_menu import MainMenu
    from config.database_mode import db_mode_manager
    from config.settings import AUTO_BACKUP_INTERVAL_HOURS
    from services.backup_service import backup_service
    from utils.database import db_manager, describe_database_status
    from utils.logger import log_error, log_system_event

    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print("=" * 64)
    print("  Library Management System")
    print("=" * 64)
    print(f"  Database mode: {mode}")
    ok, lines = describe_database_status()
    for line in lines:
        print(f"  {line}")
    if not ok:
        print("  WARNING: database connection failed. Check the database file and permissions.")
        print("           Database-dependent functions will report errors until this is fixed.")

    backup_service.start_auto_backup(AUTO_BACKUP_INTERVAL_HOURS)
    log_system_event("startup", f"Program started in {mode} mode")

    exit_code = 0
    try:
        MainMenu().run()
    except ExitProgram:
        pass
    except KeyboardInterrupt:
        print()
    except Exception as exc:  # the program must not crash with a traceback
        log_error("main", repr(exc))
        print("An unexpected error occurred. Details were written to logs/system.log.")
        exit_code = 1
    finally:
        backup_service.stop_auto_backup()
        db_manager.close_all()
        log_system_event("shutdown", "Program exited")

    print("\nThank you for using the Library Management System. Goodbye!")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
