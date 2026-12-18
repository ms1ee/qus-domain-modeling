"""Global configuration settings for the library management system."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE_DIR = os.path.dirname(SRC_DIR)

FILE_PATHS = {
    "base_dir": BASE_DIR,
    "data_dir": os.path.join(BASE_DIR, "data"),
    "db_file": os.path.join(BASE_DIR, "data", "library.db"),
    "charts_dir": os.path.join(BASE_DIR, "data", "charts"),
    "backup_dir": os.path.join(BASE_DIR, "data", "backup"),
    "export_dir": os.path.join(BASE_DIR, "data", "export"),
    "log_dir": os.path.join(BASE_DIR, "logs"),
    "log_file": os.path.join(BASE_DIR, "logs", "system.log"),
}

DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10
LOAN_LIMITS = {"user": 5, "admin": 10}
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3
AUTO_BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
CHART_RETENTION_DAYS = 7

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_NAME = "Administrator"
DEFAULT_ADMIN_PASSWORD = "admin123"


def ensure_directories():
    """Create the data, backup, chart, export and log directories if missing."""
    for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError as exc:
            print(f"Warning: cannot create directory {FILE_PATHS[key]}: {exc}")
    return True
