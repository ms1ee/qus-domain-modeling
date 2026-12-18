"""Global configuration for the library management system."""
import os

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, os.pardir))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
CHARTS_DIR = os.path.join(DATA_DIR, "charts")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
EXPORT_DIR = os.path.join(DATA_DIR, "export")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")
DB_FILE = os.path.join(DATA_DIR, "library.db")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "charts_dir": CHARTS_DIR,
    "backup_dir": BACKUP_DIR,
    "export_dir": EXPORT_DIR,
    "log_dir": LOG_DIR,
    "log_file": os.path.join(LOG_DIR, "system.log"),
    "db_file": DB_FILE,
}

LOAN_PERIOD_DAYS = 30
MAX_BORROW_USER = 5
MAX_BORROW_ADMIN = 10
LOW_STOCK_THRESHOLD = 3
DB_POOL_SIZE = 5
DB_LOCK_TIMEOUT_SECONDS = 10
AUTO_BACKUP_INTERVAL_HOURS = 24
CHART_RETENTION_DAYS = 7
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"


def ensure_directories():
    """Create the data, backup, chart, export and log directories if missing."""
    for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError as exc:
            print(f"Warning: could not create directory {FILE_PATHS[key]}: {exc}")
