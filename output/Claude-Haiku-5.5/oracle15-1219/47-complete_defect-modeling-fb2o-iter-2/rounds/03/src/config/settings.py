"""Global configuration settings for the library management system."""

import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
CHARTS_DIR = os.path.join(DATA_DIR, "charts")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
EXPORT_DIR = os.path.join(DATA_DIR, "export")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "library.db")
LOG_FILE_NAME = "system.log"

BORROW_LIMIT = 10
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
POOL_SIZE = 5

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_NAME = "Administrator"
DEFAULT_ADMIN_PASSWORD = "admin123"

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "charts_dir": CHARTS_DIR,
    "backup_dir": BACKUP_DIR,
    "export_dir": EXPORT_DIR,
    "log_dir": LOG_DIR,
    "log_file": os.path.join(LOG_DIR, LOG_FILE_NAME),
    "db_file": DEFAULT_DB_PATH,
}


def ensure_directories() -> bool:
    """Create the data, backup, export, chart and log directories.

    Returns True on success and False when a directory cannot be created.
    """
    directories = [DATA_DIR, CHARTS_DIR, BACKUP_DIR, EXPORT_DIR, LOG_DIR]
    try:
        for directory in directories:
            os.makedirs(directory, exist_ok=True)
        return True
    except OSError as exc:
        print(f"[ERROR] Cannot create required directories: {exc}")
        return False
