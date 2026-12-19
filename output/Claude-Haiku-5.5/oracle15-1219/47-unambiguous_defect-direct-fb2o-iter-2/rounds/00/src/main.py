"""Entry point of the Library Management System.

Run with:  python src/main.py
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli.app import run_app  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from utils.backup import backup_manager  # noqa: E402
from utils.database import DatabaseError, db_manager  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def report_database_status():
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode   : {mode}")
    print(f"Database file   : {db_manager.db_path}")
    connected = db_manager.test_connection()
    print(f"Connection      : {'OK' if connected else 'FAILED'}")
    if not connected:
        print("[ERROR] The database is not reachable. Check the data folder permissions.")
        return
    try:
        for table, columns in db_manager.describe_tables().items():
            print(f"\nTable '{table}':")
            for col in columns:
                flags = []
                if col.get("pk"):
                    flags.append("PRIMARY KEY")
                if col.get("notnull"):
                    flags.append("NOT NULL")
                print(f"  - {col['name']:<14} {str(col['type']):<14} {' '.join(flags)}")
    except DatabaseError:
        print("[ERROR] Unable to read table structure information.")


def main():
    print("=" * 64)
    print(" LIBRARY MANAGEMENT SYSTEM - STARTING UP")
    print("=" * 64)
    report_database_status()
    log_system_event("startup", f"mode={db_mode_manager.current_mode}")
    backup_manager.start_auto_backup()
    try:
        run_app()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting the system.")
    finally:
        backup_manager.stop_auto_backup()
        db_manager.close_all()
        log_system_event("shutdown", "system stopped")


if __name__ == "__main__":
    main()
