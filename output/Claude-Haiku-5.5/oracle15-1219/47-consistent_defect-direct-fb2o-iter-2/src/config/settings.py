"""Global configuration for the Library Management System."""

import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT_DIR = os.path.dirname(SRC_DIR)

DATA_DIR = os.path.join(ROOT_DIR, "data")
LOG_DIR = os.path.join(ROOT_DIR, "logs")
CHART_DIR = os.path.join(DATA_DIR, "charts")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
EXPORT_DIR = os.path.join(DATA_DIR, "exports")
DB_PATH = os.path.join(DATA_DIR, "library.db")

FILE_PATHS = {
    "root_dir": ROOT_DIR,
    "data_dir": DATA_DIR,
    "log_dir": LOG_DIR,
    "chart_dir": CHART_DIR,
    "backup_dir": BACKUP_DIR,
    "export_dir": EXPORT_DIR,
    "db_file": DB_PATH,
    "operation_log": os.path.join(LOG_DIR, "operation.log"),
    "system_log": os.path.join(LOG_DIR, "system.log"),
}

DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10

REGULAR_BORROW_LIMIT = 5
ADMIN_BORROW_LIMIT = 10
# Section 4.1.2: the same user cannot borrow the same book twice.
MAX_COPIES_PER_USER_PER_BOOK = 1
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 5

BACKUP_INTERVAL_SECONDS = 24 * 60 * 60

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_NAME = "Administrator"
DEFAULT_ADMIN_PASSWORD = "admin123"


def ensure_directories():
    """Create the output directories used by the system."""
    for key in ("data_dir", "log_dir", "chart_dir", "backup_dir", "export_dir"):
        os.makedirs(FILE_PATHS[key], exist_ok=True)
