"""Global configuration settings for the Library Management System."""
import os

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(ROOT_DIR, "data")

FILE_PATHS = {
    "root_dir": ROOT_DIR,
    "data_dir": DATA_DIR,
    "db_file": os.path.join(DATA_DIR, "library.db"),
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": os.path.join(ROOT_DIR, "logs"),
}

DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10

MAX_BORROW_USER = 5
MAX_BORROW_ADMIN = 10
MAX_COPIES_PER_USER_PER_BOOK = 2
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 5

AUTO_BACKUP_INTERVAL_HOURS = 24
BACKUP_KEEP_COUNT = 10
CHART_RETENTION_DAYS = 30

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"
DEFAULT_ADMIN_NAME = "Administrator"

APP_NAME = "Library Management System"
APP_VERSION = "1.0.0"


def ensure_directories():
    """Create output directories (data, charts, backup, export, logs) if missing."""
    for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            pass


ensure_directories()
