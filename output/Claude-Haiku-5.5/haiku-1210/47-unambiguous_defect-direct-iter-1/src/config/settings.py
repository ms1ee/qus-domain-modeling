"""Global configuration settings for the library management system.

All paths are resolved from the project root (the parent directory of src/),
so the program works regardless of the directory it is started from.
"""
import os

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(ROOT_DIR, "data")
LOG_DIR = os.path.join(ROOT_DIR, "logs")

FILE_PATHS = {
    "root_dir": ROOT_DIR,
    "data_dir": DATA_DIR,
    "db_file": os.path.join(DATA_DIR, "library.db"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": LOG_DIR,
    "log_file": os.path.join(LOG_DIR, "system.log"),
}

APP_NAME = "Library Management System"
APP_VERSION = "1.0.0"

# Circulation rules
LOAN_PERIOD_DAYS = 30
BORROW_LIMITS = {"user": 5, "admin": 10}
LOW_STOCK_THRESHOLD = 3

# Backup and database settings
AUTO_BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10

# Password policy
PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 20

# Default administrator created when no administrator exists
DEFAULT_ADMIN_ID = "ADMIN01"
DEFAULT_ADMIN_PASSWORD = "admin123"
DEFAULT_ADMIN_NAME = "Administrator"
