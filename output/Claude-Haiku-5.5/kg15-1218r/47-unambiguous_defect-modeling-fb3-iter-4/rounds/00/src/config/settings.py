"""Application configuration settings.

All relative paths are resolved against the current working directory,
which is the project root (the parent directory of src/).
"""
import os

FILE_PATHS = {
    "db_path": os.path.join("data", "library.db"),
    "data_dir": "data",
    "charts_dir": os.path.join("data", "charts"),
    "backup_dir": os.path.join("data", "backup"),
    "export_dir": os.path.join("data", "export"),
    "log_dir": "logs",
}

DB_TIMEOUT_SECONDS = 10
DB_POOL_SIZE = 5

MAX_BORROW_USER = 5
MAX_BORROW_ADMIN = 10
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3

BACKUP_INTERVAL_SECONDS = 24 * 60 * 60

DATE_FORMAT = "%Y-%m-%d"

DEFAULT_ADMIN_ID = "admin001"
DEFAULT_ADMIN_NAME = "Administrator"
DEFAULT_ADMIN_PASSWORD = "admin123"


def ensure_directories():
    """Create all output directories used by the program (failures are ignored)."""
    for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            pass
