"""Entry point for the Library Management System (run: python main.py)."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config.settings import APP_NAME, APP_VERSION, ensure_directories  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from utils.database import DatabaseError, db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from cli.console import ExitRequested  # noqa: E402
from cli.main_menu import MainMenu  # noqa: E402


def print_database_status():
    """Report connection status and display the structure of the PRD tables."""
    print("\nDatabase initialization")
    print("-" * 70)
    if not db_manager.test_connection():
        print(f"  Connection status : FAILED ({db_manager.db_path})")
        print("  Check the data directory permissions and the database file.")
        return False
    print(f"  Connection status : OK ({db_manager.db_path})")
    for table in ("user", "book", "user_book"):
        try:
            columns = db_manager.execute_query(f"PRAGMA table_info({table})")
        except DatabaseError as exc:
            print(f"  Table '{table}': could not be read ({exc})")
            continue
        print(f"  Table '{table}' ({len(columns)} columns):")
        for column in columns:
            flags = []
            if column["pk"]:
                flags.append("PRIMARY KEY")
            if column["notnull"]:
                flags.append("NOT NULL")
            print(f"    - {column['name']:<14} {(column['type'] or 'TEXT'):<14} {' '.join(flags)}")
    return True


def main():
    print(f"{APP_NAME} v{APP_VERSION}")
    for item in ensure_directories():
        print(f"[Warning] Could not create directory: {item}")
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    init_database()
    print_database_status()
    backup_service.start_auto_backup()
    log_system_event("STARTUP", f"{APP_NAME} v{APP_VERSION} started")
    try:
        MainMenu().run()
    except ExitRequested:
        pass
    except KeyboardInterrupt:
        print("\nInterrupted by user.")
    finally:
        backup_service.stop_auto_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "system stopped")
        print("Thank you for using the Library Management System. Goodbye!")


if __name__ == "__main__":
    main()
