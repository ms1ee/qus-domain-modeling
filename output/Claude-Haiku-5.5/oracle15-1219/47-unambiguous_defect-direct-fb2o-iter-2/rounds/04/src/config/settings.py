"""Global configuration settings for the library management system."""
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(BASE_DIR, "data")
LOG_DIR = os.path.join(BASE_DIR, "logs")

APP_NAME = "Library Management System"
APP_VERSION = "1.0.0"

FILE_PATHS = {
    "base_dir": BASE_DIR,
    "data_dir": DATA_DIR,
    "db_file": os.path.join(DATA_DIR, "library.db"),
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": LOG_DIR,
    "log_file": os.path.join(LOG_DIR, "system.log"),
}

DB_PATH = FILE_PATHS["db_file"]
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10

# Borrowing limits: regular users may hold 5 books at a time, administrators 10.
MAX_BORROW_LIMIT_USER = 5
MAX_BORROW_LIMIT_ADMIN = 10
LOAN_PERIOD_DAYS = 30
MAX_RESERVATIONS_PER_BOOK = 10
LOW_STOCK_THRESHOLD = 3

BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
CHART_RETENTION_DAYS = 30

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_NAME = "Administrator"
DEFAULT_ADMIN_PASSWORD = "admin123"


def ensure_directories():
    """Create output directories; failures are tolerated so the program keeps running."""
    for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            pass


ensure_directories()
