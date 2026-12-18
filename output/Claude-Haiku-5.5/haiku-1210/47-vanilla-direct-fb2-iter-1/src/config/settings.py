"""Global configuration constants and directory helpers."""
import os

APP_NAME = "Library Management System"
APP_VERSION = "1.0.0"

FILE_PATHS = {
    "data_dir": "data",
    "database": os.path.join("data", "library.db"),
    "backup_dir": os.path.join("data", "backup"),
    "charts_dir": os.path.join("data", "charts"),
    "export_dir": os.path.join("data", "export"),
    "log_dir": "logs",
    "log_file": os.path.join("logs", "system.log"),
}

BORROW_LIMIT_USER = 5
BORROW_LIMIT_ADMIN = 10
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"


def ensure_directories():
    """Create all output directories used by the system (failures are ignored here)."""
    for key in ("data_dir", "backup_dir", "charts_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            pass
