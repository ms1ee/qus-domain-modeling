"""Entry point of the Library Management System.

Run with:  python main.py   (from the src directory)
           python src/main.py  (from the project root)
"""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from cli.app import LibraryApp  # noqa: E402
from cli.menu import ExitApplication  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def main() -> int:
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    if not init_database():
        print("The database is not available. The system will start, but data operations may fail.")
    backup_service.start_periodic_backup()
    log_system_event("startup", "Library Management System started")
    app = LibraryApp()
    try:
        app.run()
    except ExitApplication:
        pass
    except (KeyboardInterrupt, EOFError):
        print("\nInput closed. Exiting.")
    finally:
        log_system_event("shutdown", "Library Management System stopped")
    print("Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
