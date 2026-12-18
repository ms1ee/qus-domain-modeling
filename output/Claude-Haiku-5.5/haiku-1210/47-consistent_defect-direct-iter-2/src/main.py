"""Entry point of the Library Management System.

Run from anywhere with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)


def main():
    """Start the application and return a process exit code."""
    from config.database_mode import db_mode_manager
    from utils.database import db_manager  # noqa: F401  (importing creates the tables)
    from utils.logger import log_error, log_system_event
    from cli.console import QuitProgram
    from cli.app import report_startup_status, run_application
    from services.backup_service import backup_service

    exit_code = 0
    try:
        db_mode_manager.select_database_mode(prefer_sqlite=True)
        log_system_event("STARTUP", f"database mode={db_mode_manager.current_mode}")
        report_startup_status()
        backup_service.start_periodic_backup()
        run_application()
    except QuitProgram:
        pass
    except KeyboardInterrupt:
        print("\nInterrupted by user.")
    except Exception as exc:  # last-resort guard so the program never crashes silently
        log_error("MAIN", f"{type(exc).__name__}: {exc}")
        print("A fatal error occurred. Details were written to logs/system.log.")
        exit_code = 1
    finally:
        log_system_event("SHUTDOWN", "application stopped")
        print("Goodbye!")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
