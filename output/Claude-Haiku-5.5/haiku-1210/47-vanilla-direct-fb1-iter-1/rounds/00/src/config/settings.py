"""Application-wide configuration settings."""
import os

APP_NAME = "Library Management System"
APP_VERSION = "1.0.0"

FILE_PATHS = {
    "data_dir": "data",
    "db_file": os.path.join("data", "library.db"),
    "chart_dir": os.path.join("data", "charts"),
    "backup_dir": os.path.join("data", "backup"),
    "log_dir": "logs",
    "log_file": os.path.join("logs", "system.log"),
}

DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10.0

BORROW_LIMITS = {"user": 5, "admin": 10}
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3
BACKUP_INTERVAL_HOURS = 24

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"

PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 32


def ensure_directories():
    """Create the data, chart, backup and log directories if they are missing."""
    for key in ("data_dir", "chart_dir", "backup_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError as exc:
            print(f"Warning: could not create directory {FILE_PATHS[key]}: {exc}")
