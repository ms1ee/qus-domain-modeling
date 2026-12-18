"""Entry point of the Library Management System (command-line application).

Run with:  python src/main.py
"""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from services.auth_service import auth_service  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import init_database  # noqa: E402
from ui.menus import MainMenu  # noqa: E402


def main() -> None:
    print("=" * 64)
    print("  LIBRARY MANAGEMENT SYSTEM")
    print("=" * 64)
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode: {mode}")
    if not init_database(verbose=True):
        print("WARNING: The database is not available. Login and data functions may fail.")
    backup_service.start_periodic_backup()
    try:
        MainMenu().run()
    except (KeyboardInterrupt, EOFError):
        print("\nInput closed. Shutting down.")
    finally:
        auth_service.logout()
        backup_service.stop_periodic_backup()
        print("Thank you for using the Library Management System. Goodbye!")


if __name__ == "__main__":
    main()
