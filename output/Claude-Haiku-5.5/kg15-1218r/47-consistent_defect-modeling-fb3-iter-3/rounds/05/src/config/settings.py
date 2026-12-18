"""Global configuration for the Library Management System.

All paths are absolute and derived from the project root (the parent of src/),
so the program behaves the same regardless of the current working directory.
"""

import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE_DIR = os.path.dirname(SRC_DIR)

DATA_DIR = os.path.join(BASE_DIR, "data")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
CHART_DIR = os.path.join(DATA_DIR, "charts")
EXPORT_DIR = os.path.join(DATA_DIR, "exports")
LOG_DIR = os.path.join(BASE_DIR, "logs")
DB_FILE = os.path.join(DATA_DIR, "library.db")

FILE_PATHS = {
    "base_dir": BASE_DIR,
    "data_dir": DATA_DIR,
    "log_dir": LOG_DIR,
    "backup_dir": BACKUP_DIR,
    "chart_dir": CHART_DIR,
    "export_dir": EXPORT_DIR,
    "db_file": DB_FILE,
    "operation_log": os.path.join(LOG_DIR, "operation.log"),
    "system_log": os.path.join(LOG_DIR, "system.log"),
}

DATABASE = {
    "mode": "sqlite",
    "pool_size": 5,
    "timeout": 10,
}

# Circulation rules
BORROW_LIMIT_USER = 5           # regular users (business constraint section)
BORROW_LIMIT_ADMIN = 10         # administrators
MAX_COPIES_PER_USER_PER_BOOK = 2
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 5

# Backup
AUTO_BACKUP_INTERVAL_HOURS = 24

# Default administrator account created on first initialisation
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_NAME = "Administrator"
DEFAULT_ADMIN_PASSWORD = "admin123"


def ensure_directories():
    """Create the output directories used by the program."""
    for path in (DATA_DIR, BACKUP_DIR, CHART_DIR, EXPORT_DIR, LOG_DIR):
        try:
            os.makedirs(path, exist_ok=True)
        except OSError:
            # The program keeps running; the failing feature reports its own error.
            pass


ensure_directories()
