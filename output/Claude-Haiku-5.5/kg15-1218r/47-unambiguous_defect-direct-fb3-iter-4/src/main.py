"""Entry point of the Library Management System.

Run from the project root (the parent of src/):  python src/main.py
"""

from config.database_mode import db_mode_manager
from config.settings import APP_NAME, APP_VERSION, AUTO_BACKUP_INTERVAL_SECONDS
from services.backup_service import backup_service
from ui.menus import ConsoleApp
from utils.database import db_manager, init_database
from utils.logger import log_error, log_system_event


def main():
    print(f"Starting {APP_NAME} v{APP_VERSION} ...")
    database_ready = False
    try:
        db_mode_manager.select_database_mode(prefer_sqlite=True)
        database_ready = init_database(verbose=True)
    except Exception as exc:  # startup must never crash
        log_error("startup", str(exc))
        print("Database startup check failed. See logs/system.log for details.")
    if not database_ready:
        print("WARNING: The database is not fully available. Some features may fail. "
              "Check the database path in config/settings.py.")

    backup_service.start_auto_backup(AUTO_BACKUP_INTERVAL_SECONDS)
    log_system_event("STARTUP", f"{APP_NAME} v{APP_VERSION} started; database_ready={database_ready}")

    try:
        ConsoleApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\nSession interrupted. Exiting safely.")
    finally:
        backup_service.stop_auto_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", f"{APP_NAME} stopped")


if __name__ == "__main__":
    main()
