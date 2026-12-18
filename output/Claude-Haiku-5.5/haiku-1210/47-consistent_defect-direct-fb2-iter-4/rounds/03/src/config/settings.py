"""Global configuration settings for the library management system."""

import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT_DIR = os.path.dirname(SRC_DIR)
DATA_DIR = os.path.join(ROOT_DIR, "data")
LOG_DIR = os.path.join(ROOT_DIR, "logs")

FILE_PATHS = {
    "root_dir": ROOT_DIR,
    "data_dir": DATA_DIR,
    "db_file": os.path.join(DATA_DIR, "library.db"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "chart_dir": os.path.join(DATA_DIR, "charts"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": LOG_DIR,
    "operation_log": os.path.join(LOG_DIR, "operation.log"),
    "system_log": os.path.join(LOG_DIR, "system.log"),
}

# Connection pool size for the SQLite backend.
DB_POOL_SIZE = 5

# Circulation constraints.
REGULAR_BORROW_LIMIT = 5
ADMIN_BORROW_LIMIT = 10
# A user may not borrow the same book twice (PRD 4.1.2 duplicate borrowing check).
MAX_COPIES_PER_USER = 1
LOAN_PERIOD_DAYS = 30

# Inventory warning threshold (books with stock below this are reported).
LOW_STOCK_THRESHOLD = 5

# Automatic backup interval in seconds (daily).
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60

# Password length limits.
PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 40
