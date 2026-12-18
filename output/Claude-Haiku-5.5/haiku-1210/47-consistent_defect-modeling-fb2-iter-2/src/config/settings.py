"""Application-wide configuration constants and file locations."""
import os
from pathlib import Path

APP_NAME = "Library Management System"
APP_VERSION = "1.0.0"

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
LOG_DIR = PROJECT_ROOT / "logs"

FILE_PATHS = {
    "project_root": str(PROJECT_ROOT),
    "data_dir": str(DATA_DIR),
    "db_file": str(DATA_DIR / "library.db"),
    "backup_dir": str(DATA_DIR / "backup"),
    "chart_dir": str(DATA_DIR / "charts"),
    "export_dir": str(DATA_DIR / "export"),
    "log_dir": str(LOG_DIR),
    "operation_log": str(LOG_DIR / "operation.log"),
    "system_log": str(LOG_DIR / "system.log"),
}

MAX_BORROW_REGULAR = 5
MAX_BORROW_ADMIN = 10
MAX_SAME_BOOK_BORROW = 1
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 5
AUTO_BACKUP_INTERVAL_HOURS = 24
CHART_RETENTION_DAYS = 7
CONNECTION_POOL_SIZE = 5

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_NAME = "System Administrator"
DEFAULT_ADMIN_PASSWORD = "admin123"


def ensure_directories():
    """Create all output directories used by the program."""
    for key in ("data_dir", "backup_dir", "chart_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            pass


ensure_directories()
