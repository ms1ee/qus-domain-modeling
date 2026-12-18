"""Project-wide configuration settings.

All paths are derived from the location of this file, so the program can be
started from any working directory.
"""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE_DIR = os.path.dirname(SRC_DIR)
DATA_DIR = os.path.join(BASE_DIR, "data")

FILE_PATHS = {
    "base_dir": BASE_DIR,
    "data_dir": DATA_DIR,
    "db_file": os.path.join(DATA_DIR, "library.db"),
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": os.path.join(BASE_DIR, "logs"),
}

APP_VERSION = "1.0.0"

# Circulation constraints (configurable)
LOAN_PERIOD_DAYS = 30
MAX_BORROW_LIMIT = 5
LOW_STOCK_THRESHOLD = 3

# Backup scheduling
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60

# Database connection pool / timeouts
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10

# Account bootstrap (change the password after the first login)
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"
