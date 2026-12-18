"""Application-wide configuration.

All paths are relative to the project root (the parent of src/).
"""
import os

APP_NAME = "Library Management System"

DATA_DIR = os.path.join("data")
CHARTS_DIR = os.path.join("data", "charts")
BACKUP_DIR = os.path.join("data", "backup")
LOG_DIR = "logs"
DB_FILE = os.path.join("data", "library.db")

FILE_PATHS = {
    "data_dir": DATA_DIR,
    "charts_dir": CHARTS_DIR,
    "backup_dir": BACKUP_DIR,
    "log_dir": LOG_DIR,
    "db_file": DB_FILE,
}

LOAN_PERIOD_DAYS = 30
MAX_BORROW_LIMIT = 10
LOW_STOCK_THRESHOLD = 3
DB_POOL_SIZE = 5
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_NAME = "Administrator"
# Change this value before deploying; it is only used to seed the first administrator.
DEFAULT_ADMIN_PASSWORD = "admin123"
