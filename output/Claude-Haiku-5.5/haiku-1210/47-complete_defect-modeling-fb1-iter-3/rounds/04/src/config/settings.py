"""Global configuration settings for the library management system."""
import os

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(_SRC_DIR)

_DATA_DIR = os.path.join(PROJECT_ROOT, "data")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": _DATA_DIR,
    "db_file": os.path.join(_DATA_DIR, "library.db"),
    "charts_dir": os.path.join(_DATA_DIR, "charts"),
    "backup_dir": os.path.join(_DATA_DIR, "backup"),
    "export_dir": os.path.join(_DATA_DIR, "export"),
    "log_dir": os.path.join(PROJECT_ROOT, "logs"),
}

BORROW_LIMIT = 5
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3
BACKUP_INTERVAL_HOURS = 24
DB_POOL_SIZE = 5
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"
DATE_FORMAT = "%Y-%m-%d"


def ensure_directories():
    """Create the output directories (data, charts, backup, export, logs)."""
    for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError as exc:
            print(f"Warning: could not create directory {FILE_PATHS[key]}: {exc}")
