"""Entry point for the Library Management System.

Run with:  python src/main.py   (or  python main.py  from inside src/)
"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config import settings  # noqa: E402
from config.database_mode import db_mode_manager  # noqa: E402
from utils.chart_generator import chart_generator  # noqa: E402
from utils.database import init_database  # noqa: E402
from services.backup_service import auto_backup_scheduler  # noqa: E402
from services.user_service import user_service  # noqa: E402
from cli.io_utils import ExitApplication  # noqa: E402
from cli.menus import run_app  # noqa: E402


def main():
    settings.ensure_directories()
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    if not init_database():
        print("The database is unavailable. Check the messages above and try again.")
        return 1
    user_service.ensure_default_admin()
    chart_generator.cleanup_old_charts()
    auto_backup_scheduler.start(settings.AUTO_BACKUP_INTERVAL_HOURS)
    print(f"\nWelcome to the Library Management System v{settings.APP_VERSION}")
    print("Type a menu number or shortcut letter. Type h for shortcut help.")
    try:
        run_app()
    except (ExitApplication, KeyboardInterrupt, EOFError):
        print("\nGoodbye!")
    finally:
        auto_backup_scheduler.stop()
        db_manager_close()
    return 0


def db_manager_close():
    from utils.database import db_manager
    db_manager.close_all()


if __name__ == "__main__":
    sys.exit(main())
