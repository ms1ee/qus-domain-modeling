"""Entry point of the Library Management System (run with: python main.py)."""
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from config.settings import APP_NAME, APP_VERSION, BACKUP_INTERVAL_HOURS  # noqa: E402
from cli.menus import main_menu  # noqa: E402
from services.backup_service import backup_service  # noqa: E402
from utils.database import db_manager, init_database  # noqa: E402
from utils.logger import log_system_event  # noqa: E402


def _print_table_structure():
    print("Database table structure:")
    for table, columns in db_manager.describe_schema().items():
        print(f"  Table: {table}")
        for col in columns:
            flags = []
            if col.get("pk"):
                flags.append("PRIMARY KEY")
            if col.get("notnull"):
                flags.append("NOT NULL")
            print(f"    - {col['name']:<14} {str(col.get('type') or ''):<14} {' '.join(flags)}")


def main():
    print("=" * 64)
    print(f"  {APP_NAME} v{APP_VERSION}")
    print("=" * 64)
    try:
        mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
        print(f"Database mode: {mode}")
        if not db_manager.test_connection():
            print("Database connection: FAILED")
            print(f"Cannot open database file: {db_manager.db_path}")
            print("Check the path in config/settings.py and the file permissions.")
            return 1
        if not init_database():
            print("Database initialization failed. See logs/system.log for details.")
            return 1
        print(f"Database connection: OK ({db_manager.db_path})")
        _print_table_structure()
        print("Default administrator account: 'admin' (initial password: admin123 - change it after login)")
        backup_service.backup_if_due(BACKUP_INTERVAL_HOURS)
        backup_service.start_periodic_backup(BACKUP_INTERVAL_HOURS)
        log_system_event("STARTUP", f"{APP_NAME} v{APP_VERSION} started")
        main_menu()
    except (KeyboardInterrupt, EOFError):
        print()
    except Exception as exc:  # last-resort guard so the program never crashes silently
        from utils.logger import log_error
        log_error("main", repr(exc))
        print("A fatal error occurred. Details were written to logs/system.log.")
        return 1
    finally:
        backup_service.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "System stopped")
    print("Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
