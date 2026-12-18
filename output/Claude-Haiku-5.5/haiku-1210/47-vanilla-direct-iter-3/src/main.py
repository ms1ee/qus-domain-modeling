"""Entry point for the Library Management System."""
import sys

from config.database_mode import db_mode_manager
from config.settings import BACKUP_INTERVAL_HOURS
from utils.backup import backup_manager
from utils.database import db_manager, init_database
from ui.menus import LibraryApp


def main():
    print("Starting the Library Management System...")
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    if not init_database():
        print("Startup aborted: the database is not available. Check the configuration and try again.")
        return 1
    backup_manager.start_periodic_backup(BACKUP_INTERVAL_HOURS)
    app = LibraryApp()
    try:
        app.run()
    except (EOFError, KeyboardInterrupt):
        print("\nInput closed. Shutting down.")
    finally:
        db_manager.close_all()
    print("Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
