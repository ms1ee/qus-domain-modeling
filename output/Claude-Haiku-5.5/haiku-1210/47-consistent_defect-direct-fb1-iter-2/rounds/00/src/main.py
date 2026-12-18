"""Entry point for the Library Management System.

Run with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli import menus  # noqa: E402
from cli.console import ExitProgram  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from utils.backup_manager import backup_manager  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def main():
    print("Library Management System")
    print("-" * 60)
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode: {db_mode_manager.mode}")
    if not init_database():
        print("Warning: database initialization reported problems. Some features may not work.")
    backup_manager.start_periodic_backup()
    log_system_event("STARTUP", "application started")
    try:
        menus.main_menu()
    except ExitProgram:
        pass
    except KeyboardInterrupt:
        print("\nInterrupted by user.")
    except Exception as exc:  # last-resort safety net
        log_error("main", f"{type(exc).__name__}: {exc}")
        print("A fatal error occurred. Details were written to logs/system.log.")
    finally:
        backup_manager.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "application stopped")
    print("Goodbye!")


if __name__ == "__main__":
    main()
