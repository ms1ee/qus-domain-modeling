"""Application bootstrap: startup diagnostics, automatic backups and the main menu loop."""
import threading

from cli.console import print_header
from cli.menus import main_menu, print_database_status
from config import settings
from config.database_mode import db_mode_manager
from services.backup_service import backup_service
from utils.database import db_manager
from utils.logger import log_error, log_system_event

_stop_event = threading.Event()


def _auto_backup_loop():
    """Create a backup every BACKUP_INTERVAL_SECONDS until the program stops."""
    while not _stop_event.wait(settings.BACKUP_INTERVAL_SECONDS):
        try:
            backup_service.create_backup()
        except Exception as exc:
            log_error("auto_backup", repr(exc))


def start_auto_backup():
    thread = threading.Thread(target=_auto_backup_loop, name="auto-backup", daemon=True)
    thread.start()
    return thread


def run():
    """Start the system: database checks, background backups, then the main menu."""
    settings.ensure_directories()
    print_header("Library Management System")
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    print_database_status()
    start_auto_backup()
    log_system_event("startup", "library management system started")
    try:
        main_menu()
    except (KeyboardInterrupt, SystemExit):
        print("\nGoodbye!")
    finally:
        _stop_event.set()
        db_manager.close_all()
        log_system_event("shutdown", "library management system stopped")
        print("System closed.")
