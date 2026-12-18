"""Library Management System - command-line entry point.

Run with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.settings import ensure_directories  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from ui.base_menu import ExitProgram  # noqa: E402
from ui.main_menu import MainMenu  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main():
    """Start the application. Returns a process exit code."""
    try:
        ensure_directories()
    except OSError as exc:
        print(f"Cannot create output directories: {exc}")
        return 1

    if not init_database(verbose=True):
        print("The database could not be initialized. Please check the database settings and try again.")
        return 1

    log_system_event("STARTUP", "Library Management System started")
    backup_service.start_auto_backup()
    print("\nWelcome to the Library Management System. Type ? in any menu for shortcut help.")
    exit_code = 0
    try:
        MainMenu().run()
    except ExitProgram:
        pass
    except (KeyboardInterrupt, EOFError):
        print("\nInterrupted.")
    except Exception as exc:  # Last-resort guard so the program ends gracefully.
        print(f"Unexpected fatal error: {exc}")
        exit_code = 1
    finally:
        backup_service.stop_auto_backup()
        db_manager.reset_pool()
        log_system_event("SHUTDOWN", "Library Management System stopped")
    print("Goodbye!")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
