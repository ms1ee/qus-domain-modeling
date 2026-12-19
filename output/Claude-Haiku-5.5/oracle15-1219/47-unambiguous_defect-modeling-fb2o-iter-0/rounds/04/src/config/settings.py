"""Global configuration settings for the library management system."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE_DIR = os.path.dirname(SRC_DIR)
DATA_DIR = os.path.join(BASE_DIR, "data")
LOG_DIR = os.path.join(BASE_DIR, "logs")

FILE_PATHS = {
    "base_dir": BASE_DIR,
    "data_dir": DATA_DIR,
    "log_dir": LOG_DIR,
    "log_file": os.path.join(LOG_DIR, "system.log"),
    "chart_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "export"),
}

APP_NAME = "Library Management System"
APP_VERSION = "1.0.0"

# Database settings (SQLite is the default and only active mode)
DATABASE_PATH = os.path.join(DATA_DIR, "library.db")
POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10

# Circulation rules
MAX_BORROW_USER = 5
MAX_BORROW_ADMIN = 10
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3

# Backup and chart maintenance
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
CHART_RETENTION_DAYS = 7

# Validation limits
STUDENT_ID_MIN_LEN = 4
STUDENT_ID_MAX_LEN = 12
PASSWORD_MIN_LEN = 6
PASSWORD_MAX_LEN = 32


def ensure_directories():
    """Create all output directories. Returns True if every directory exists."""
    success = True
    for key in ("data_dir", "log_dir", "chart_dir", "backup_dir", "export_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError as exc:
            success = False
            print(f"Warning: could not create directory {FILE_PATHS[key]}: {exc}")
    return success
