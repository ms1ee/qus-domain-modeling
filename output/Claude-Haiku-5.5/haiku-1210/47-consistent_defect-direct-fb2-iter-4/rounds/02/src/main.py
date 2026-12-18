"""Entry point of the Library Management System.

Run with:  python src/main.py
"""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.menus import run_main_menu  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from utils.backup import backup_manager  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402

BANNER = r"""
  ==============================================================
     LIBRARY MANAGEMENT SYSTEM  -  command-line edition
  ==============================================================
"""


def main():
    print(BANNER)
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode   : {mode}")
    try:
        init_database(verbose=True)
    except Exception as exc:  # startup must not crash
        print(f"[X] Database initialisation failed: {exc}")

    backup_path = backup_manager.create_backup()
    if backup_path:
        print(f"[OK] Startup backup created: {backup_path}")
    backup_manager.start_periodic_backup()
    log_system_event("startup", "library management system started")

    try:
        run_main_menu()
    except KeyboardInterrupt:
        print("\nInterrupted by user.")
    finally:
        backup_manager.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("shutdown", "library management system stopped")
    print("Thank you for using the Library Management System. Goodbye!")


if __name__ == "__main__":
    main()
