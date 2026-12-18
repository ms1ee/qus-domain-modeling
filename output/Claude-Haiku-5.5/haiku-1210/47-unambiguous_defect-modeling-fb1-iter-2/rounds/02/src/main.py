"""Entry point for the Library Management System (run: python main.py from src/)."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.console import ExitRequested, print_header  # noqa: E402
from cli.main_menu import MainMenu  # noqa: E402
from utils.backup_manager import backup_manager  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def main() -> int:
    print_header("LIBRARY MANAGEMENT SYSTEM")
    init_database(verbose=True)
    print("Default administrator: student ID 'admin'. Change its password after first login.")
    backup_manager.start_auto_backup()
    log_system_event("STARTUP", "library management system started")
    exit_code = 0
    try:
        MainMenu().run()
    except ExitRequested:
        pass
    except KeyboardInterrupt:
        pass
    except Exception as exc:  # keep the failure contained and report it
        log_error("MAIN", f"{type(exc).__name__}: {exc}")
        print("A fatal error occurred. Details were written to logs/system.log.")
        exit_code = 1
    finally:
        backup_manager.stop_auto_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "library management system stopped")
    print("Thank you for using the Library Management System. Goodbye!")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
