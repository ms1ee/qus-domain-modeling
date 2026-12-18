"""Entry point: run with `python src/main.py` from the project root."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cli.console import ExitRequested, print_title  # noqa: E402
from cli.main_menu import run_main_menu  # noqa: E402
from config.settings import APP_NAME, APP_VERSION  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def main():
    print_title(f"{APP_NAME} v{APP_VERSION}")
    if not init_database(verbose=True):
        print("The database could not be initialised. Please check the configuration and try again.")
        return 1

    backup_service.start_auto_backup()
    log_system_event("startup", f"{APP_NAME} v{APP_VERSION} started")
    exit_code = 0
    try:
        run_main_menu()
    except ExitRequested:
        pass
    except KeyboardInterrupt:
        print()
    except Exception as exc:  # last line of defence: never show a traceback to the user
        log_error("main", f"{type(exc).__name__}: {exc}")
        print("An unexpected error occurred. The system is shutting down safely.")
        exit_code = 1
    finally:
        backup_service.stop_auto_backup()
        db_manager.close_all()
        log_system_event("shutdown", "System stopped")
    print("Goodbye!")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
