"""Entry point for the Library Management System (run: python main.py from src/)."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import AUTO_BACKUP_INTERVAL_HOURS, ensure_directories  # noqa: E402
from cli.main_menu import run_main_menu  # noqa: E402
from cli.menu_utils import ExitProgram  # noqa: E402
from utils.backup import backup_manager  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def main():
    try:
        ensure_directories()
        mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
        print("Starting Library Management System...")
        print(f"Database mode: {mode}")
        if not init_database(verbose=True):
            print("The database is unavailable. Check the configuration and logs/system.log.")
            return 1
        backup_manager.start_auto_backup(AUTO_BACKUP_INTERVAL_HOURS)
        log_system_event("STARTUP", f"mode={mode}")
        run_main_menu()
    except ExitProgram:
        pass
    except KeyboardInterrupt:
        print("\nInterrupted by user.")
    except Exception as exc:  # last-resort guard so the program never crashes
        log_error("main", repr(exc))
        print("An unexpected error occurred. Details were written to the log file.")
        return 1
    finally:
        backup_manager.stop_auto_backup()
        log_system_event("SHUTDOWN", "program exited")
        db_manager.close_pool()
        print("Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
