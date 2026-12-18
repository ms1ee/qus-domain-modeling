"""Application-wide configuration: file locations, business limits and helpers."""
import os

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(ROOT_DIR, "data")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
CHART_DIR = os.path.join(DATA_DIR, "charts")
EXPORT_DIR = os.path.join(DATA_DIR, "export")
LOG_DIR = os.path.join(ROOT_DIR, "logs")

FILE_PATHS = {
    "root_dir": ROOT_DIR,
    "data_dir": DATA_DIR,
    "db_file": os.path.join(DATA_DIR, "library.db"),
    "backup_dir": BACKUP_DIR,
    "chart_dir": CHART_DIR,
    "export_dir": EXPORT_DIR,
    "log_dir": LOG_DIR,
    "operation_log": os.path.join(LOG_DIR, "operation.log"),
    "system_log": os.path.join(LOG_DIR, "system.log"),
}

DATABASE_SETTINGS = {"pool_size": 5, "timeout": 10.0}

MAX_BORROW_USER = 5          # regular users
MAX_BORROW_ADMIN = 10        # administrators
MAX_COPIES_PER_USER = 2      # same book, per user
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 5      # statistics: stock quantity below this value
BACKUP_INTERVAL_HOURS = 24
BACKUP_KEEP = 10

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"


def ensure_directories():
    """Create data, backup, chart, export and log directories. Returns False on failure."""
    try:
        for key in ("data_dir", "backup_dir", "chart_dir", "export_dir", "log_dir"):
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        return True
    except OSError:
        return False


ensure_directories()
