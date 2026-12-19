"""Entry point of the Library Management System. Run with: python src/main.py"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)


def main():
    from cli.ui import print_header
    from config.database_mode import db_mode_manager
    from services.user_service import user_service
    from utils.backup import backup_manager
    from utils.database import db_manager, report_database_status
    from utils.logger import log_error, log_system_event

    print_header("LIBRARY MANAGEMENT SYSTEM")
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    report_database_status()
    if user_service.ensure_default_admin():
        print("A default administrator was created: ID 'admin', password 'admin123'.")
        print("Please log in and change this password as soon as possible.")
    backup_manager.start_auto_backup()
    log_system_event("startup", "system started")

    from cli.main_menu import run_main_menu

    try:
        run_main_menu()
    except (EOFError, KeyboardInterrupt):
        print("\nInput closed. Exiting the system.")
    except Exception as exc:
        log_error("main", repr(exc))
        print("An unexpected error occurred. The system is shutting down safely.")
    finally:
        backup_manager.stop_auto_backup()
        db_manager.close_all()
        log_system_event("shutdown", "system stopped")
        print("Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
