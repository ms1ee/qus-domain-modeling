"""Entry point for the Library Management System (run: python src/main.py)."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from services.backup_service import backup_service  # noqa: E402
from ui.console import ExitRequested, print_error, print_info  # noqa: E402
from ui.main_menu import run_app  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def main() -> int:
    exit_code = 0
    log_system_event("startup", "Library management system started")
    try:
        run_app()
    except ExitRequested:
        pass
    except KeyboardInterrupt:
        print()
    except Exception as exc:
        log_error("main", repr(exc))
        print_error("An unexpected error occurred. See logs/system.log. Exiting safely.")
        exit_code = 1
    finally:
        backup_service.stop_auto_backup()
        log_system_event("shutdown", "Library management system stopped")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
