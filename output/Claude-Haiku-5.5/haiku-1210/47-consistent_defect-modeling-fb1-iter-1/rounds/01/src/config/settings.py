"""Application-wide configuration constants and directory helpers."""
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

APP_NAME = "Library Management System"
APP_VERSION = "1.0.0"

DATA_DIR = os.path.join(PROJECT_ROOT, "data")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
CHART_DIR = os.path.join(DATA_DIR, "charts")
EXPORT_DIR = os.path.join(DATA_DIR, "export")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")
SQLITE_DB_PATH = os.path.join(DATA_DIR, "library.db")

FILE_PATHS = {
    "log_dir": LOG_DIR,
    "operation_log": os.path.join(LOG_DIR, "operation.log"),
    "system_log": os.path.join(LOG_DIR, "system.log"),
    "data_dir": DATA_DIR,
    "backup_dir": BACKUP_DIR,
    "chart_dir": CHART_DIR,
    "export_dir": EXPORT_DIR,
    "sample_data": os.path.join(DATA_DIR, "sample_data.json"),
}

MAX_BORROW_REGULAR = 5
MAX_BORROW_ADMIN = 10
MAX_COPIES_PER_BOOK = 2
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 5
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
POOL_SIZE = 5

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"


def ensure_directories():
    """Create the data, backup, chart, export and log directories if missing."""
    for path in (DATA_DIR, BACKUP_DIR, CHART_DIR, EXPORT_DIR, LOG_DIR):
        try:
            os.makedirs(path, exist_ok=True)
        except OSError as exc:
            print(f"Warning: cannot create directory {path}: {exc}")
