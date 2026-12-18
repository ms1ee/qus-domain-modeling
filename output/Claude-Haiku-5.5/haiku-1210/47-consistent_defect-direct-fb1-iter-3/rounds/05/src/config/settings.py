"""Global configuration settings for the library management system."""

import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(BASE_DIR, "data")
LOG_DIR = os.path.join(BASE_DIR, "logs")

FILE_PATHS = {
    "base_dir": BASE_DIR,
    "data_dir": DATA_DIR,
    "db_file": os.path.join(DATA_DIR, "library.db"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "log_dir": LOG_DIR,
    "sample_data": os.path.join(DATA_DIR, "sample_data.json"),
}

# Circulation rules
REGULAR_BORROW_LIMIT = 5
ADMIN_BORROW_LIMIT = 10
MAX_COPIES_PER_USER_BOOK = 2
LOAN_PERIOD_DAYS = 30

# Inventory rules
LOW_STOCK_THRESHOLD = 5
WARNING_STOCK_THRESHOLD = 3

# Backup rules
AUTO_BACKUP_INTERVAL_HOURS = 24

# Default administrator created on first start-up
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"
DEFAULT_ADMIN_NAME = "Administrator"


def ensure_directories():
    """Create the output directories used by the system if they do not exist."""
    for key in ("data_dir", "backup_dir", "charts_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            pass


ensure_directories()
