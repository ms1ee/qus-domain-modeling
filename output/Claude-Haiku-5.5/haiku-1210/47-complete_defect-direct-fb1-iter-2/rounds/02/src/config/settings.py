"""Global configuration settings for the library management system."""
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
CHARTS_DIR = os.path.join(DATA_DIR, "charts")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
EXPORT_DIR = os.path.join(DATA_DIR, "export")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "charts_dir": CHARTS_DIR,
    "backup_dir": BACKUP_DIR,
    "export_dir": EXPORT_DIR,
    "log_dir": LOG_DIR,
}

DB_MODE_SQLITE = "sqlite"
DB_MODE_MYSQL = "mysql"  # Documented only; no MySQL driver is bundled.
SQLITE_DB_PATH = os.path.join(DATA_DIR, "library.db")
DB_POOL_SIZE = 5

MAX_BORROW_LIMIT = 5
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3
AUTO_BACKUP_INTERVAL_HOURS = 24

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_NAME = "Administrator"
DEFAULT_ADMIN_PASSWORD = os.environ.get("LIBRARY_ADMIN_PASSWORD", "admin123")


def ensure_directories():
    """Create the data, backup, chart, export and log directories.

    Returns True when all directories exist, False otherwise.
    """
    all_ok = True
    for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            all_ok = False
    return all_ok
